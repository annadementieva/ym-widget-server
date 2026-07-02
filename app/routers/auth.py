"""
Эндпоинты авторизации.

Флоу:
1. Пользователь в Android-приложении получает токен Яндекс Музыки
   (через Yandex OAuth или ввод токена вручную)
2. Отправляет POST /auth/login с этим токеном
3. Сервер проверяет токен через ЯМ API, создаёт/обновляет пользователя
4. Возвращает наш JWT для дальнейших запросов
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import create_access_token, get_current_user
from app.models import NowPlaying, User
from app.schemas import FcmTokenUpdate, LoginRequest, MessageResponse, NowPlayingInfo, TokenResponse, UserInfo
from app.services.yandex_music import get_user_info

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    """
    Принимает токен Яндекс Музыки.
    Возвращает JWT для авторизации в нашем API.
    """
    ym_info = await get_user_info(body.ym_token)
    if not ym_info:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Не удалось проверить токен Яндекс Музыки. Проверь токен и попробуй снова.",
        )

    yandex_uid = ym_info["uid"]

    # Найти или создать пользователя
    result = await db.execute(select(User).where(User.yandex_uid == yandex_uid))
    user = result.scalar_one_or_none()

    if user:
        # Обновляем токен и данные профиля
        user.ym_token = body.ym_token
        user.login = ym_info.get("login")
        user.display_name = ym_info.get("display_name")
        user.avatar_url = ym_info.get("avatar_url")
        logger.info(f"Пользователь вошёл: {yandex_uid} ({ym_info.get('login')})")
    else:
        user = User(
            yandex_uid=yandex_uid,
            login=ym_info.get("login"),
            display_name=ym_info.get("display_name"),
            avatar_url=ym_info.get("avatar_url"),
            ym_token=body.ym_token,
        )
        db.add(user)
        logger.info(f"Новый пользователь: {yandex_uid} ({ym_info.get('login')})")

    await db.commit()

    return TokenResponse(access_token=create_access_token(yandex_uid))


@router.post("/fcm-token", response_model=MessageResponse)
async def update_fcm_token(
    body: FcmTokenUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Обновить FCM-токен устройства.
    Вызывается при каждом запуске приложения — токен может меняться.
    """
    current_user.fcm_token = body.fcm_token
    await db.commit()
    return MessageResponse(message="FCM токен обновлён")


@router.get("/me", response_model=UserInfo)
async def get_me(current_user: User = Depends(get_current_user)):
    """Получить информацию о текущем пользователе."""
    return current_user


@router.get("/me/now-playing", response_model=NowPlayingInfo | None)
async def get_me_now_playing(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Что сейчас играет у самого пользователя."""
    from datetime import datetime, timezone
    from app.config import settings

    result = await db.execute(
        select(NowPlaying).where(NowPlaying.user_id == current_user.id)
    )
    np = result.scalar_one_or_none()

    if not np or not np.track_id:
        return None

    played_at = np.played_at
    if played_at and played_at.tzinfo is None:
        played_at = played_at.replace(tzinfo=timezone.utc)

    now = datetime.now(timezone.utc)
    is_online = (
        played_at is not None
        and (now - played_at).total_seconds() <= settings.ONLINE_THRESHOLD_SECONDS
    )

    return NowPlayingInfo(
        track_id=np.track_id,
        track_title=np.track_title,
        artist=np.artist,
        album=np.album,
        cover_url=np.cover_url,
        duration_ms=np.duration_ms,
        played_at=played_at,
        is_online=is_online,
    )
