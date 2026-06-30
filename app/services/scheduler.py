"""
Фоновый планировщик: каждые POLLING_INTERVAL_SECONDS секунд
опрашивает Яндекс Музыку для всех пользователей и обновляет NowPlaying.
Если трек изменился — шлёт FCM всем, кто добавил этого пользователя в виджет.
"""

import logging
from datetime import datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import AsyncSessionLocal
from app.models import Friendship, NowPlaying, User
from app.services import fcm, yandex_music

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler(timezone="UTC")


async def _poll_user(user: User, session) -> None:
    """Опросить ЯМ для одного пользователя и обновить NowPlaying."""
    track = await yandex_music.get_last_track(user.ym_token)
    now = datetime.now(timezone.utc)

    if not user.now_playing:
        user.now_playing = NowPlaying(user_id=user.id)
        session.add(user.now_playing)

    np = user.now_playing
    np.polled_at = now

    if track is None:
        # Не смогли получить — оставляем старые данные, просто обновляем время опроса
        return

    # Трек изменился? (не считаем "изменением" первый опрос после рестарта)
    had_previous = np.track_id is not None
    track_changed = had_previous and np.track_id != track.track_id

    np.track_id = track.track_id
    np.track_title = track.title
    np.artist = track.artist
    np.album = track.album
    np.cover_url = track.cover_url
    np.duration_ms = track.duration_ms
    # played_at обновляем только при реальной смене трека
    if track_changed:
        np.played_at = now
        logger.info(f"[{user.yandex_uid}] новый трек: {track.artist} — {track.title}")
        await _notify_followers(user, track, session)


async def _notify_followers(user: User, track, session) -> None:
    """Найти всех, кто следит за этим пользователем, и отправить им FCM."""
    # Все пользователи, у которых этот user добавлен как друг
    result = await session.execute(
        select(User)
        .join(Friendship, Friendship.user_id == User.id)
        .where(Friendship.friend_id == user.id)
        .where(User.fcm_token.isnot(None))
    )
    followers = result.scalars().all()

    if not followers:
        return

    tokens = [f.fcm_token for f in followers if f.fcm_token]
    if tokens:
        sent = await fcm.send_widget_updates_batch(
            tokens=tokens,
            friend_uid=user.yandex_uid,
            track_title=track.title,
            artist=track.artist,
            cover_url=track.cover_url,
        )
        logger.info(f"FCM отправлен {sent}/{len(tokens)} подписчикам {user.yandex_uid}")


async def poll_all_users() -> None:
    """Основная задача планировщика — опросить всех пользователей."""
    async with AsyncSessionLocal() as session:
        # Загружаем только тех, на кого хотя бы один человек подписан
        # (нет смысла опрашивать пользователей без подписчиков)
        result = await session.execute(
            select(User)
            .join(Friendship, Friendship.friend_id == User.id)
            .options(selectinload(User.now_playing))
            .distinct()
        )
        users = result.scalars().all()

        logger.debug(f"Опрашиваем {len(users)} пользователей...")

        for user in users:
            try:
                await _poll_user(user, session)
            except Exception as e:
                logger.error(f"Ошибка опроса пользователя {user.yandex_uid}: {e}")

        await session.commit()


def start_scheduler() -> None:
    scheduler.add_job(
        poll_all_users,
        trigger="interval",
        seconds=settings.POLLING_INTERVAL_SECONDS,
        id="poll_ym",
        replace_existing=True,
        max_instances=1,  # не запускать параллельно если прошлый ещё работает
    )
    scheduler.start()
    logger.info(f"Планировщик запущен (интервал: {settings.POLLING_INTERVAL_SECONDS}с)")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Планировщик остановлен")
