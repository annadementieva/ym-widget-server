from datetime import datetime
from typing import Optional
from pydantic import BaseModel


# ───────────────────────── Auth ─────────────────────────

class LoginRequest(BaseModel):
    """Клиент передаёт токен Яндекс Музыки — мы возвращаем наш JWT."""
    ym_token: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class FcmTokenUpdate(BaseModel):
    fcm_token: str


# ───────────────────────── User ─────────────────────────

class UserInfo(BaseModel):
    yandex_uid: str
    login: Optional[str]
    display_name: Optional[str]
    avatar_url: Optional[str]

    class Config:
        from_attributes = True


# ───────────────────────── NowPlaying ───────────────────

class NowPlayingInfo(BaseModel):
    track_id: Optional[str]
    track_title: Optional[str]
    artist: Optional[str]
    album: Optional[str]
    cover_url: Optional[str]
    duration_ms: Optional[int]
    played_at: Optional[datetime]
    is_online: bool  # играл ли трек недавно

    class Config:
        from_attributes = True


# ───────────────────────── Friends ──────────────────────

class AddFriendRequest(BaseModel):
    """Добавить друга по его yandex_uid или логину."""
    yandex_uid: Optional[str] = None
    login: Optional[str] = None


class FriendNowPlaying(BaseModel):
    """Один друг + что он слушает прямо сейчас."""
    user: UserInfo
    now_playing: Optional[NowPlayingInfo]


class FriendsNowResponse(BaseModel):
    friends: list[FriendNowPlaying]


class MessageResponse(BaseModel):
    message: str
