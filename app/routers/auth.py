"""
Эндпоинты авторизации.

Новый флоу (без YM-токена на сервере):
1. Приложение на телефоне вызывает api.music.yandex.net/account/status ЛОКАЛЬНО
2. Получает yandex_uid и display_name
3. Отправляет POST /auth/login с {yandex_uid, display_name, device_token}
4. Сервер создаёт/находит пользователя, возвращает JWT
5. YM-токен НИКОГДА не покидает устройство пользователя
"""

import hashlib
import logging
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.deps import create_access_token, get_current_user
from app.models import Friendship, NowPlaying, Reaction, User
from app.schemas import (
    DeviceFlowPollRequest, FcmTokenUpdate, LoginRequest, MessageResponse,
    NowPlayingInfo, NowPlayingPushRequest, ReactionInfo, TokenResponse, UserInfo,
)
from app.services import fcm

def _ym_client_id()     -> str: return settings.YANDEX_CLIENT_ID
def _ym_client_secret() -> str: return settings.YANDEX_CLIENT_SECRET

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


# ── Device Flow прокси (oauth.yandex.ru недоступен с мобильных сетей РФ) ────

@router.post("/device-flow/start")
async def device_flow_start():
    """Прокси к oauth.yandex.ru/device/code — Railway доступен, мобильная сеть — нет."""
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            "https://oauth.yandex.ru/device/code",
            data={"client_id": _ym_client_id(), "client_secret": _ym_client_secret()},
        )
    if not resp.is_success:
        raise HTTPException(status_code=502, detail=f"Yandex OAuth error: {resp.text}")
    return resp.json()


@router.post("/device-flow/poll")
async def device_flow_poll(body: DeviceFlowPollRequest):
    """Прокси к oauth.yandex.ru/token — возвращает токен или authorization_pending."""
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            "https://oauth.yandex.ru/token",
            data={
                "grant_type": "device_code",
                "code": body.device_code,        # Яндекс ждёт "code", не "device_code"
                "client_id": _ym_client_id(),
                "client_secret": _ym_client_secret(),
            },
        )
    # Возвращаем JSON как есть — клиент сам разберёт access_token vs error
    return resp.json()


# ─────────────────────────────────────────────────────────────────────────────

def _hash_token(device_token: str) -> str:
    return hashlib.sha256(device_token.encode()).hexdigest()


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    """
    Регистрация / вход без передачи YM-токена.
    Идентификатор пользователя — yandex_uid, полученный на устройстве.
    """
    token_hash = _hash_token(body.device_token)

    result = await db.execute(select(User).where(User.yandex_uid == body.yandex_uid))
    user = result.scalar_one_or_none()

    if user:
        # Обновляем device_token и профиль (разрешаем смену устройства / переустановку)
        user.device_token_hash = token_hash
        if body.display_name:
            user.display_name = body.display_name
        if body.login:
            user.login = body.login
        logger.info(f"Вход: {body.yandex_uid} ({body.login})")
    else:
        user = User(
            yandex_uid=body.yandex_uid,
            login=body.login,
            display_name=body.display_name,
            device_token_hash=token_hash,
        )
        db.add(user)
        logger.info(f"Новый пользователь: {body.yandex_uid} ({body.login})")

    await db.commit()
    return TokenResponse(access_token=create_access_token(body.yandex_uid))


@router.post("/fcm-token", response_model=MessageResponse)
async def update_fcm_token(
    body: FcmTokenUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    current_user.fcm_token = body.fcm_token
    await db.commit()
    return MessageResponse(message="FCM токен обновлён")


@router.get("/me", response_model=UserInfo)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/me/now-playing", response_model=MessageResponse)
async def push_now_playing(
    body: NowPlayingPushRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Устройство пушит текущий трек пользователя.
    YM-токен на сервер не передаётся — только данные о треке.
    При смене трека отправляет FCM подписчикам.
    """
    result = await db.execute(
        select(NowPlaying).where(NowPlaying.user_id == current_user.id)
    )
    np = result.scalar_one_or_none()
    now = datetime.now(timezone.utc)

    track_changed = False

    if np:
        if body.track_id and np.track_id != body.track_id:
            track_changed = True
            np.played_at = now
        elif not body.track_id:
            np.played_at = None
        np.track_id    = body.track_id
        np.album_id    = body.album_id
        np.track_title = body.track_title
        np.artist      = body.artist
        np.album       = body.album
        np.cover_url   = body.cover_url
        np.duration_ms = body.duration_ms
        np.pushed_at   = now
    else:
        np = NowPlaying(
            user_id    = current_user.id,
            track_id   = body.track_id,
            album_id   = body.album_id,
            track_title= body.track_title,
            artist     = body.artist,
            album      = body.album,
            cover_url  = body.cover_url,
            duration_ms= body.duration_ms,
            played_at  = now if body.track_id else None,
            pushed_at  = now,
        )
        db.add(np)
        track_changed = bool(body.track_id)

    await db.commit()

    # FCM уведомление подписчикам при смене трека
    if track_changed and body.track_id:
        try:
            followers_result = await db.execute(
                select(User)
                .join(Friendship, Friendship.user_id == User.id)
                .where(Friendship.friend_id == current_user.id)
                .where(User.fcm_token.isnot(None))
            )
            followers = followers_result.scalars().all()
            tokens = [f.fcm_token for f in followers if f.fcm_token]
            if tokens:
                await fcm.send_widget_updates_batch(
                    tokens=tokens,
                    friend_uid=current_user.yandex_uid,
                    track_title=body.track_title or "",
                    artist=body.artist or "",
                    cover_url=body.cover_url,
                )
        except Exception as e:
            logger.warning(f"FCM ошибка: {e}")

    return MessageResponse(message="ok")


@router.get("/me/now-playing", response_model=NowPlayingInfo | None)
async def get_me_now_playing(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Что сейчас играет у самого пользователя."""
    result = await db.execute(
        select(NowPlaying).where(NowPlaying.user_id == current_user.id)
    )
    np = result.scalar_one_or_none()

    if not np or not np.track_id:
        return None

    played_at = np.played_at
    if played_at and played_at.tzinfo is None:
        played_at = played_at.replace(tzinfo=timezone.utc)

    pushed_at = np.pushed_at
    if pushed_at and pushed_at.tzinfo is None:
        pushed_at = pushed_at.replace(tzinfo=timezone.utc)

    now = datetime.now(timezone.utc)
    # Онлайн = пушили в последние ONLINE_THRESHOLD_SECONDS секунд
    is_online = (
        pushed_at is not None
        and (now - pushed_at).total_seconds() <= settings.ONLINE_THRESHOLD_SECONDS
    )

    rx_result = await db.execute(
        select(Reaction, User)
        .join(User, User.id == Reaction.sender_id)
        .where(
            Reaction.receiver_id == current_user.id,
            Reaction.track_id == np.track_id,
        )
    )
    reactions = [
        ReactionInfo(
            emoji=r.emoji,
            sender_yandex_uid=u.yandex_uid,
            sender_display_name=u.display_name,
        )
        for r, u in rx_result.all()
    ]

    return NowPlayingInfo(
        track_id   = np.track_id,
        album_id   = np.album_id,
        track_title= np.track_title,
        artist     = np.artist,
        album      = np.album,
        cover_url  = np.cover_url,
        duration_ms= np.duration_ms,
        played_at  = played_at,
        is_online  = is_online,
        reactions  = reactions,
    )
