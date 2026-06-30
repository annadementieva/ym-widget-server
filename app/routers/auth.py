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
from app.models import User
from app.schemas import FcmTokenUpdate, LoginRequest, MessageResponse, TokenResponse, UserInfo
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
