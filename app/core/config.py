from pathlib import Path
from typing import Literal

from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    API_TITLE: str
    API_VERSION: str = "1.0.0"
    API_SUMMARY: str | None = None

    ENVIRONMENT: Literal["local", "production"]

    # auth
    SECRET_KEY: str  # to generate one, run: openssl rand -hex 32

    # sessions
    REDIS_URL: str = "redis://localhost:6379/0"
    SESSION_EXPIRE_SECONDS: int = 1800  # idle timeout, 30 min
    SESSION_MAX_AGE_SECONDS: int = 60 * 60 * 24 * 30  # absolute cap, 30 days

    # admin ui
    ADMIN_USERNAME: str
    ADMIN_PASSWORD: str

    # db
    DATABASE_URI: str = "sqlite+aiosqlite:///./sqlite.db"

    # object storage (going with CF R2)
    R2_ACCESS_KEY_ID: str | None = None
    R2_SECRET_ACCESS_KEY: str | None = None
    R2_BUCKET_NAME: str | None = None
    R2_ENDPOINT_URL: str | None = None
    R2_REGION: str = "auto"

    # file upload size limit
    MAX_FILE_SIZE_MB: int = 25

    LOGGING_DIR: str = ".logs"

    @computed_field()
    @property
    def LOGGING_DIR_PATH(self) -> Path:
        path = Path(self.LOGGING_DIR)
        path.mkdir(exist_ok=True)
        return path

    @computed_field()
    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def API_PREFIX(self) -> str:
        api_major = self.API_VERSION.split(".")[0]
        return f"/api/v{api_major}"


settings = AppSettings()
