"""
Отправка push-уведомлений через Firebase Cloud Messaging.
Уведомление не показывается пользователю — это data-only push,
который будит виджет на Android чтобы он перерисовался.
"""

import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

_firebase_initialized = False


def _init_firebase() -> bool:
    global _firebase_initialized
    if _firebase_initialized:
        return True

    try:
        import firebase_admin
        from firebase_admin import credentials

        from app.config import settings

        cred_path = settings.FIREBASE_CREDENTIALS_PATH
        if not os.path.exists(cred_path):
            logger.warning(
                f"Firebase credentials не найдены: {cred_path}. "
                "FCM push-уведомления отключены."
            )
            return False

        cred = credentials.Certificate(cred_path)
        firebase_admin.initialize_app(cred)
        _firebase_initialized = True
        logger.info("Firebase инициализирован.")
        return True

    except Exception as e:
        logger.error(f"Ошибка инициализации Firebase: {e}")
        return False


async def send_widget_update(
    fcm_token: str,
    friend_uid: str,
    track_title: str,
    artist: str,
    cover_url: Optional[str] = None,
) -> bool:
    """
    Отправить data-push на устройство пользователя.
    Android-приложение перехватит его и обновит виджет без показа уведомления.

    :param fcm_token: FCM-токен устройства получателя
    :param friend_uid: ЯМ uid друга, у которого изменился трек
    :param track_title: Название нового трека
    :param artist: Исполнитель
    :param cover_url: URL обложки (опционально)
    :return: True если отправлено успешно
    """
    if not _init_firebase():
        return False

    try:
        from firebase_admin import messaging

        message = messaging.Message(
            data={
                "type": "widget_update",
                "friend_uid": friend_uid,
                "track_title": track_title,
                "artist": artist,
                "cover_url": cover_url or "",
            },
            token=fcm_token,
            android=messaging.AndroidConfig(
                priority="normal",
                # Тихий пуш — не создаёт уведомление в шторке
                direct_boot_ok=True,
            ),
        )

        messaging.send(message)
        return True

    except Exception as e:
        logger.error(f"FCM send error (token={fcm_token[:20]}...): {e}")
        return False


async def send_widget_updates_batch(
    tokens: list[str],
    friend_uid: str,
    track_title: str,
    artist: str,
    cover_url: Optional[str] = None,
) -> int:
    """
    Отправить пуш сразу нескольким устройствам (до 500 за раз — лимит FCM).
    Возвращает количество успешно отправленных.
    """
    if not tokens or not _init_firebase():
        return 0

    try:
        from firebase_admin import messaging

        data = {
            "type": "widget_update",
            "friend_uid": friend_uid,
            "track_title": track_title,
            "artist": artist,
            "cover_url": cover_url or "",
        }

        messages = [
            messaging.Message(
                data=data,
                token=token,
                android=messaging.AndroidConfig(priority="normal", direct_boot_ok=True),
            )
            for token in tokens[:500]
        ]

        response = messaging.send_each(messages)
        success_count = response.success_count
        if response.failure_count:
            logger.warning(f"FCM batch: {response.failure_count} ошибок из {len(messages)}")
        return success_count

    except Exception as e:
        logger.error(f"FCM batch send error: {e}")
        return 0
