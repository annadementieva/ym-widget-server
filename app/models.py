from datetime import datetime
from sqlalchemy import BigInteger, DateTime, ForeignKey, String, UniqueConstraint, func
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

    # Хеш device_token — устройство идентифицирует себя UUID'ом, сервер хранит только хеш
    # YM-токен на сервере НЕ хранится — токен остаётся только на устройстве пользователя
    device_token_hash: Mapped[str] = mapped_column(String(128), nullable=True)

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

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    friend_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped["User"] = relationship(foreign_keys=[user_id], back_populates="friendships")
    friend: Mapped["User"] = relationship(foreign_keys=[friend_id])


class NowPlaying(Base):
    """Последний известный трек пользователя — пушится самим устройством."""
    __tablename__ = "now_playing"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)

    track_id: Mapped[str] = mapped_column(String(64), nullable=True)
    album_id: Mapped[str] = mapped_column(String(64), nullable=True)
    track_title: Mapped[str] = mapped_column(String(512), nullable=True)
    artist: Mapped[str] = mapped_column(String(512), nullable=True)
    album: Mapped[str] = mapped_column(String(512), nullable=True)
    cover_url: Mapped[str] = mapped_column(String(1024), nullable=True)
    duration_ms: Mapped[int] = mapped_column(BigInteger, nullable=True)

    played_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    pushed_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)  # когда устройство последний раз пушило

    user: Mapped["User"] = relationship(back_populates="now_playing")


class Reaction(Base):
    """Реакция (❤️ или 💔) одного пользователя на текущий трек другого."""
    __tablename__ = "reactions"
    __table_args__ = (
        UniqueConstraint("sender_id", "receiver_id", "track_id", name="uq_reaction"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    receiver_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    track_id: Mapped[str] = mapped_column(String(64))
    emoji: Mapped[str] = mapped_column(String(8))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    sender: Mapped["User"] = relationship(foreign_keys=[sender_id])
    receiver: Mapped["User"] = relationship(foreign_keys=[receiver_id])
