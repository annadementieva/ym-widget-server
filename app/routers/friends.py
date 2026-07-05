"""
Эндпоинты для управления друзьями и получения их активности.
"""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.models import Friendship, NowPlaying, Reaction, User
from app.schemas import (
    AddFriendRequest,
    FriendNowPlaying,
    FriendsNowResponse,
    MessageResponse,
    NowPlayingInfo,
    ReactionInfo,
    UserInfo,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/friends", tags=["friends"])


@router.post("/add", response_model=MessageResponse)
async def add_friend(
    body: AddFriendRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Добавить друга в виджет по yandex_uid.
    Друг должен быть зарегистрирован в нашем приложении.
    """
    if not body.yandex_uid and not body.login:
        raise HTTPException(status_code=400, detail="Укажи yandex_uid или login")

    # Найти друга в нашей БД
    query = select(User)
    if body.yandex_uid:
        query = query.where(User.yandex_uid == body.yandex_uid)
    else:
        query = query.where(User.login == body.login)

    result = await db.execute(query)
    friend = result.scalar_one_or_none()

    if not friend:
        if not settings.is_admin(current_user.yandex_uid):
            raise HTTPException(
                status_code=404,
                detail="Пользователь не найден. Попроси друга сначала установить приложение.",
            )
        # Администратор может добавить ещё не зарегистрированного пользователя —
        # создаём placeholder, который заполнится когда друг войдёт сам.
        if not body.yandex_uid:
            raise HTTPException(status_code=400, detail="Для предварительного добавления нужен yandex_uid")
        friend = User(
            yandex_uid   = body.yandex_uid,
            login        = body.login,
            display_name = body.display_name,
        )
        db.add(friend)
        await db.flush()  # получаем friend.id до commit
        logger.info(f"Создан placeholder-пользователь {body.yandex_uid} ({body.display_name}) администратором {current_user.yandex_uid}")

    if friend.id == current_user.id:
        raise HTTPException(status_code=400, detail="Нельзя добавить себя в друзья")

    # Уже добавлен?
    existing = await db.execute(
        select(Friendship).where(
            Friendship.user_id == current_user.id,
            Friendship.friend_id == friend.id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Этот пользователь уже добавлен")

    # Лимит: максимум 9 друзей в виджете
    count_result = await db.execute(
        select(Friendship).where(Friendship.user_id == current_user.id)
    )
    if len(count_result.scalars().all()) >= 9:
        raise HTTPException(status_code=400, detail="Максимум 9 друзей в виджете")

    friendship = Friendship(user_id=current_user.id, friend_id=friend.id)
    db.add(friendship)
    await db.commit()

    logger.info(f"{current_user.yandex_uid} добавил друга {friend.yandex_uid}")
    return MessageResponse(message=f"Друг {friend.display_name or friend.login} добавлен")


@router.post("/accept-invite", response_model=MessageResponse)
async def accept_invite(
    body: AddFriendRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Принять инвайт-ссылку: добавляем друг друга взаимно.
    body.yandex_uid — uid того, кто прислал ссылку.
    """
    if not body.yandex_uid:
        raise HTTPException(status_code=400, detail="Нужен yandex_uid отправителя")

    result = await db.execute(select(User).where(User.yandex_uid == body.yandex_uid))
    inviter = result.scalar_one_or_none()

    if not inviter:
        raise HTTPException(status_code=404, detail="Пользователь не найден. Попроси друга установить приложение.")
    if inviter.id == current_user.id:
        raise HTTPException(status_code=400, detail="Нельзя добавить себя")

    # 1. Текущий пользователь → отправитель
    ex1 = await db.execute(
        select(Friendship).where(
            Friendship.user_id == current_user.id,
            Friendship.friend_id == inviter.id,
        )
    )
    if not ex1.scalar_one_or_none():
        cnt1 = await db.execute(select(Friendship).where(Friendship.user_id == current_user.id))
        if len(cnt1.scalars().all()) < 9:
            db.add(Friendship(user_id=current_user.id, friend_id=inviter.id))

    # 2. Отправитель → текущий пользователь (взаимно)
    ex2 = await db.execute(
        select(Friendship).where(
            Friendship.user_id == inviter.id,
            Friendship.friend_id == current_user.id,
        )
    )
    if not ex2.scalar_one_or_none():
        cnt2 = await db.execute(select(Friendship).where(Friendship.user_id == inviter.id))
        if len(cnt2.scalars().all()) < 9:
            db.add(Friendship(user_id=inviter.id, friend_id=current_user.id))

    await db.commit()
    logger.info(f"Инвайт принят: {current_user.yandex_uid} ↔ {inviter.yandex_uid}")
    return MessageResponse(message=f"Вы добавили друг друга с {inviter.display_name or inviter.login}")


@router.delete("/{yandex_uid}", response_model=MessageResponse)
async def remove_friend(
    yandex_uid: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Убрать друга из виджета."""
    result = await db.execute(
        select(Friendship)
        .join(User, User.id == Friendship.friend_id)
        .where(Friendship.user_id == current_user.id)
        .where(User.yandex_uid == yandex_uid)
    )
    friendship = result.scalar_one_or_none()

    if not friendship:
        raise HTTPException(status_code=404, detail="Такой друг не найден")

    await db.delete(friendship)
    await db.commit()
    return MessageResponse(message="Друг удалён")


@router.get("/now", response_model=FriendsNowResponse)
async def get_friends_now(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Получить список друзей и что они слушают прямо сейчас.
    Основной эндпоинт для виджета.
    """
    result = await db.execute(
        select(User)
        .join(Friendship, Friendship.friend_id == User.id)
        .where(Friendship.user_id == current_user.id)
        .options(selectinload(User.now_playing))
        .order_by(Friendship.created_at)
    )
    friends = result.scalars().all()

    threshold_seconds = settings.ONLINE_THRESHOLD_SECONDS
    now = datetime.now(timezone.utc)

    items = []
    for friend in friends:
        np = friend.now_playing
        now_playing_info = None

        if np and np.track_id:
            played_at = np.played_at
            if played_at and played_at.tzinfo is None:
                played_at = played_at.replace(tzinfo=timezone.utc)

            is_online = (
                played_at is not None
                and (now - played_at).total_seconds() <= threshold_seconds
            )

            # Реакции на текущий трек друга
            rx_result = await db.execute(
                select(Reaction, User)
                .join(User, User.id == Reaction.sender_id)
                .where(
                    Reaction.receiver_id == friend.id,
                    Reaction.track_id == np.track_id,
                )
            )
            rx_rows = rx_result.all()
            reactions = [
                ReactionInfo(
                    emoji=r.emoji,
                    sender_yandex_uid=u.yandex_uid,
                    sender_display_name=u.display_name,
                )
                for r, u in rx_rows
            ]
            my_reaction = next(
                (r.emoji for r, u in rx_rows if r.sender_id == current_user.id),
                None,
            )

            now_playing_info = NowPlayingInfo(
                track_id=np.track_id,
                album_id=np.album_id,
                track_title=np.track_title,
                artist=np.artist,
                album=np.album,
                cover_url=np.cover_url,
                duration_ms=np.duration_ms,
                played_at=played_at,
                is_online=is_online,
            )
        else:
            reactions = []
            my_reaction = None

        items.append(
            FriendNowPlaying(
                user=UserInfo(
                    yandex_uid=friend.yandex_uid,
                    login=friend.login,
                    display_name=friend.display_name,
                    avatar_url=friend.avatar_url,
                ),
                now_playing=now_playing_info,
                reactions=reactions,
                my_reaction=my_reaction,
            )
        )

    return FriendsNowResponse(friends=items)


@router.get("/list", response_model=list[UserInfo])
async def list_friends(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Получить список добавленных друзей (без данных о прослушивании)."""
    result = await db.execute(
        select(User)
        .join(Friendship, Friendship.friend_id == User.id)
        .where(Friendship.user_id == current_user.id)
        .order_by(Friendship.created_at)
    )
    friends = result.scalars().all()
    return [
        UserInfo(
            yandex_uid=f.yandex_uid,
            login=f.login,
            display_name=f.display_name,
            avatar_url=f.avatar_url,
        )
        for f in friends
    ]
