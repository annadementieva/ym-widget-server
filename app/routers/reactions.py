"""
Реакции на треки друзей (❤️ / 💔).
Одна реакция на пару (sender, receiver, track_id). Обновляется при повторной отправке.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import Reaction, User
from app.schemas import MessageResponse, ReactRequest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/reactions", tags=["reactions"])

ALLOWED_EMOJIS = {"❤️", "💔"}


@router.post("", response_model=MessageResponse)
async def send_reaction(
    body: ReactRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Отправить (или обновить) реакцию на текущий трек друга.
    emoji должен быть ❤️ или 💔.
    """
    if body.emoji not in ALLOWED_EMOJIS:
        raise HTTPException(status_code=400, detail="Допустимые реакции: ❤️ и 💔")

    # Найти получателя
    result = await db.execute(
        select(User).where(User.yandex_uid == body.receiver_yandex_uid)
    )
    receiver = result.scalar_one_or_none()
    if not receiver:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    if receiver.id == current_user.id:
        raise HTTPException(status_code=400, detail="Нельзя реагировать на свой трек")

    # Upsert: найти существующую реакцию или создать новую
    result = await db.execute(
        select(Reaction).where(
            Reaction.sender_id == current_user.id,
            Reaction.receiver_id == receiver.id,
            Reaction.track_id == body.track_id,
        )
    )
    reaction = result.scalar_one_or_none()

    if reaction:
        reaction.emoji = body.emoji
        logger.info(f"{current_user.yandex_uid} обновил реакцию на трек {body.track_id}: {body.emoji}")
    else:
        reaction = Reaction(
            sender_id=current_user.id,
            receiver_id=receiver.id,
            track_id=body.track_id,
            emoji=body.emoji,
        )
        db.add(reaction)
        logger.info(f"{current_user.yandex_uid} отреагировал на трек {body.track_id}: {body.emoji}")

    await db.commit()
    return MessageResponse(message="Реакция отправлена")
