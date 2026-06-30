from datetime import datetime
from sqlalchemy import BigInteger, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class User(Base):
    """Зарегистрированный пользователь приложения."""
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    yandex_uid: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    login: Mapped[str] = mapped_column(String(128), nullable=True)
    display_name: Mapped[str] = mapped_column(String(256), nullable=True)
    avatar_url: Mapped[str] = mapped_column(String(512), nullable=True)

    # Токен Яндекс Музыки — используем для опроса API
    ym_token: Mapped[str] = mapped_column(String(512))

    # FCM-токен устройства — для пуш-уведомлений на виджет
    fcm_token: Mapped[str] = mapped_column(String(512), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    # Связи
    now_playing: Mapped["NowPlaying"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    friendships: Mapped[list["Friendship"]] = relationship(
        foreign_keys="Friendship.user_id",
        back_populates="user",
        cascade="all, delete-orphan",
    )


class Friendship(Base):
    """Связь: user следит за friend (видит его в виджете)."""
    __tablename__ = "friendships"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Кто добавил
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Кого добавил (отслеживаемый друг)
    friend_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped["User"] = relationship(foreign_keys=[user_id], back_populates="friendships")
    friend: Mapped["User"] = relationship(foreign_keys=[friend_id])


class NowPlaying(Base):
    """Последний известный трек пользователя."""
    __tablename__ = "now_playing"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)

    track_id: Mapped[str] = mapped_column(String(64), nullable=True)
    track_title: Mapped[str] = mapped_column(String(512), nullable=True)
    artist: Mapped[str] = mapped_column(String(512), nullable=True)
    album: Mapped[str] = mapped_column(String(512), nullable=True)
    cover_url: Mapped[str] = mapped_column(String(1024), nullable=True)
    duration_ms: Mapped[int] = mapped_column(BigInteger, nullable=True)

    # Когда последний раз трек изменился
    played_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    # Когда последний раз мы успешно опросили ЯМ
    polled_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)

    user: Mapped["User"] = relationship(back_populates="now_playing")
