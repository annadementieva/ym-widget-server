from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    SECRET_KEY: str = "dev-secret-change-in-production"
    DATABASE_URL: str = "sqlite+aiosqlite:///./data/app.db"
    FIREBASE_CREDENTIALS_PATH: str = "./firebase-credentials.json"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 525600  # ~1 год
    POLLING_INTERVAL_SECONDS: int = 60
    ONLINE_THRESHOLD_SECONDS: int = 300  # 5 минут

    class Config:
        env_file = ".env"


settings = Settings()
