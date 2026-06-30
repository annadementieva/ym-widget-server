"""
Обёртка над yandex-music-api для получения данных о прослушивании.

Используем синхронный Client + asyncio.to_thread() вместо ClientAsync,
так как aiohttp имеет проблемы с SSL на Python 3.13+.

Ключевой момент: у Яндекс Музыки нет endpoint'а "сейчас играет" для чужого пользователя.
Мы получаем историю прослушивания через токен каждого пользователя (/music-history)
и смотрим на самый свежий трек.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from yandex_music import Client

logger = logging.getLogger(__name__)


@dataclass
class TrackInfo:
    track_id: str
    title: str
    artist: str
    album: str
    cover_url: Optional[str]
    duration_ms: Optional[int]
    played_at: datetime


def _get_user_info_sync(ym_token: str) -> Optional[dict]:
    client = Client(ym_token).init()
    status = client.me
    if not status or not status.account:
        return None

    account = status.account
    uid = str(account.uid)
    login = account.login or ""
    display_name = account.display_name or account.full_name or login

    avatar_url = None
    if hasattr(status, "avatar_url") and status.avatar_url:
        avatar_url = status.avatar_url

    return {
        "uid": uid,
        "login": login,
        "display_name": display_name,
        "avatar_url": avatar_url,
    }


def _get_last_track_sync(ym_token: str) -> Optional[TrackInfo]:
    client = Client(ym_token).init()
    history = client.music_history(full_models_count=1)

    if not history:
        return None

    # Структура: history.history_tabs[i].items[j].tracks[k].data.item_id
    # item_id содержит только track_id и album_id — full_model всегда None
    tabs = getattr(history, "history_tabs", None)
    if not tabs:
        logger.debug(f"history_tabs отсутствует в объекте типа {type(history)}")
        return None

    # Ищем первый доступный трек
    track_id: Optional[str] = None
    album_id: Optional[str] = None

    for tab in tabs:
        for item in (getattr(tab, "items", None) or []):
            for t in (getattr(item, "tracks", None) or []):
                data = getattr(t, "data", None)
                if data is None:
                    continue
                iid = getattr(data, "item_id", None)
                if iid is None:
                    continue
                tid = getattr(iid, "track_id", None)
                aid = getattr(iid, "album_id", None)
                if tid:
                    track_id = str(tid)
                    album_id = str(aid) if aid else None
                    break
            if track_id:
                break
        if track_id:
            break

    if not track_id:
        logger.debug("Треки в history_tabs не найдены")
        return None

    # full_model=None — делаем второй запрос для получения названия/обложки
    track_key = f"{track_id}:{album_id}" if album_id else track_id
    tracks = client.tracks([track_key])
    if not tracks:
        logger.debug(f"client.tracks([{track_key!r}]) вернул пустой список")
        return None

    track = tracks[0]

    title = getattr(track, "title", None) or "Неизвестный трек"
    artists = (
        ", ".join(a.name for a in (getattr(track, "artists", None) or []) if a.name)
        or "Неизвестный исполнитель"
    )

    album = ""
    albums = getattr(track, "albums", None) or []
    if albums:
        album = getattr(albums[0], "title", None) or ""

    cover_url = None
    cover_uri = getattr(track, "cover_uri", None)
    if cover_uri:
        cover_url = "https://" + cover_uri.replace("%%", "400x400")

    return TrackInfo(
        track_id=track_id,
        title=title,
        artist=artists,
        album=album,
        cover_url=cover_url,
        duration_ms=getattr(track, "duration_ms", None),
        # ЯМ отдаёт только дату без точного времени — scheduler сам поставит played_at=now при смене трека
        played_at=datetime.now(timezone.utc),
    )


async def get_user_info(ym_token: str) -> Optional[dict]:
    try:
        return await asyncio.to_thread(_get_user_info_sync, ym_token)
    except Exception as e:
        logger.error(f"get_user_info error: {e}")
        return None


async def get_last_track(ym_token: str) -> Optional[TrackInfo]:
    try:
        return await asyncio.to_thread(_get_last_track_sync, ym_token)
    except Exception as e:
        logger.error(f"get_last_track error: {e}")
        return None


async def find_user_by_login(login: str) -> Optional[dict]:
    """
    Найти пользователя ЯМ по логину.
    Возвращает dict с uid и login, если нашли.

    Примечание: публичные профили ЯМ доступны по URL
    music.yandex.ru/users/{login}/playlists — но API для поиска по логину
    не задокументировано. Здесь оставляем заготовку.
    """
    # TODO: реализовать поиск через API или парсинг публичного профиля
    # Пока что пользователи добавляют друг друга по yandex_uid
    raise NotImplementedError("Поиск по логину пока не реализован. Используйте yandex_uid.")
