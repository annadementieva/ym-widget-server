from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    SECRET_KEY: str = "dev-secret-change-in-production"
    DATABASE_URL: str = "sqlite+aiosqlite:///./data/app.db"
    FIREBASE_CREDENTIALS_PATH: str = "./firebase-credentials.json"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 525600  # ~1 год
    POLLING_INTERVAL_SECONDS: int = 60
    ONLINE_THRESHOLD_SECONDS: int = 300  # 5 минут

    # Яндекс OAuth — credentials зарегистрированного приложения
    YANDEX_CLIENT_ID:     str = ""
    YANDEX_CLIENT_SECRET: str = ""

    # Uid-ы, которым разрешено добавлять друзей даже если те ещё не установили приложение.
    # Задаётся в Railway как ADMIN_YANDEX_UIDS=123456789,987654321
    ADMIN_YANDEX_UIDS: str = ""

    def is_admin(self, yandex_uid: str) -> bool:
        if not self.ADMIN_YANDEX_UIDS:
            return False
        return yandex_uid in {uid.strip() for uid in self.ADMIN_YANDEX_UIDS.split(",")}

    class Config:
        env_file = ".env"


settings = Settings()
