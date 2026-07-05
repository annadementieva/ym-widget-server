from datetime import datetime
from typing import Optional
from pydantic import BaseModel


# ───────────────────────── Auth ─────────────────────────

class DeviceFlowPollRequest(BaseModel):
    device_code: str


class LoginRequest(BaseModel):
    """
    Клиент получает yandex_uid ЛОКАЛЬНО (вызывая ЯМ API сам),
    затем регистрируется/входит у нас.
    YM-токен на сервер НЕ передаётся.
    """
    yandex_uid: str
    display_name: Optional[str] = None
    login: Optional[str] = None
    device_token: str          # UUID, сгенерированный на устройстве при первом запуске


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


# ───────────────────────── Reactions ────────────────────

class ReactionInfo(BaseModel):
    emoji: str
    sender_yandex_uid: str
    sender_display_name: Optional[str]


class ReactRequest(BaseModel):
    receiver_yandex_uid: str
    track_id: str
    emoji: str


# ───────────────────────── NowPlaying ───────────────────

class NowPlayingPushRequest(BaseModel):
    """Устройство пушит текущий трек — YM-токен на сервер не уходит."""
    track_id: Optional[str] = None
    album_id: Optional[str] = None
    track_title: Optional[str] = None
    artist: Optional[str] = None
    album: Optional[str] = None
    cover_url: Optional[str] = None
    duration_ms: Optional[int] = None
    is_online: bool = True        # False = пользователь остановил воспроизведение


class NowPlayingInfo(BaseModel):
    track_id: Optional[str]
    album_id: Optional[str] = None
    track_title: Optional[str]
    artist: Optional[str]
    album: Optional[str]
    cover_url: Optional[str]
    duration_ms: Optional[int]
    played_at: Optional[datetime]
    is_online: bool
    reactions: list[ReactionInfo] = []

    class Config:
        from_attributes = True


# ───────────────────────── Friends ──────────────────────

class AddFriendRequest(BaseModel):
    yandex_uid: Optional[str] = None
    login: Optional[str] = None
    display_name: Optional[str] = None


class FriendNowPlaying(BaseModel):
    user: UserInfo
    now_playing: Optional[NowPlayingInfo]
    reactions: list[ReactionInfo] = []
    my_reaction: Optional[str] = None


class FriendsNowResponse(BaseModel):
    friends: list[FriendNowPlaying]


class MessageResponse(BaseModel):
    message: str
