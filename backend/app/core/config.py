from typing import Literal

from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str
    API_VERSION: str = "1.0.0"
    API_SUMMARY: str | None = None

    ENVIRONMENT: Literal["local", "staging", "production"] = "local"

    # auth
    SECRET_KEY: str  # to generate one, run: openssl rand -hex 32

    # error tracking (optional, set in prod to enable)
    SENTRY_DSN: str | None = None

    # sessions
    REDIS_URL: str
    SESSION_EXPIRE_SECONDS: int = 1800  # idle timeout, 30 min
    SESSION_MAX_AGE_SECONDS: int = 60 * 60 * 24 * 30  # absolute cap, 30 days

    # admin ui
    ADMIN_USERNAME: str
    ADMIN_PASSWORD: str

    # db
    DATABASE_URI: str

    # object storage (going with CF R2)
    R2_ACCESS_KEY_ID: str | None = None
    R2_SECRET_ACCESS_KEY: str | None = None
    R2_BUCKET_NAME: str | None = None
    R2_ENDPOINT_URL: str | None = None
    R2_REGION: str = "auto"

    # billing
    DODO_API_KEY: str
    DODO_WEBHOOK_KEY: str
    DODO_ENV: Literal["test_mode", "live_mode"] = "test_mode"
    TRIAL_PERIOD_DAYS: int = (
        0  # 0 = no trial; >0 to offer a free trial on all new subscriptions
    )

    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_TLS: bool = False
    SMTP_STARTTLS: bool = False
    EMAIL_FROM: str = "noreply@example.com"

    # used to build links in emails
    FRONTEND_URL: str = (
        "http://localhost:3000"  # public base URL of the frontend (used in email links)
    )

    # token TTLs
    EMAIL_VERIFY_EXPIRE_HOURS: int = 24
    EMAIL_RESET_EXPIRE_HOURS: int = 1
    INVITE_EXPIRE_HOURS: int = 72  # org invite links expire after 3 days

    # file upload size limit
    MAX_FILE_SIZE_MB: int = 25

    @computed_field()
    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def API_PREFIX(self) -> str:
        api_major = self.API_VERSION.split(".")[0]
        return f"/v{api_major}"


settings = AppSettings()
