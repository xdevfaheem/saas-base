import os
import warnings
from typing import Literal

from pydantic import PostgresDsn, computed_field, model_validator
from pydantic_core import MultiHostUrl
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing_extensions import Self


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_ignore_empty=True, env_file="../.env", extra="ignore"
    )

    PROJECT_NAME: str
    VERSION: str
    ENVIRONMENT: Literal["local", "production"]
    SECRET_KEY: str

    # 60 minutes * 24 hours * 8 days = 8 days
    COOKIE_EXPIRE_SECONDS: int = 24 * 8 * 60 * 60

    POSTGRES_SERVER: str
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str = ""
    POSTGRES_DB: str = ""

    @computed_field
    @property
    def DATABASE_URI(self) -> MultiHostUrl:
        return PostgresDsn.build(
            scheme="postgresql+psycopg",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_SERVER,
            port=self.POSTGRES_PORT,
            path=f"/{self.POSTGRES_DB}",
        )

    S3_ENDPOINT: str
    S3_ACCESS_KEY: str
    S3_SECRET_KEY: str
    S3_BUCKET: str
    LOCAL_STORAGE_DIR: str

    FILE_CHUNK_SIZE: int = 1024 * 1024  # 1MB
    LOGGING_DIR: str
    LOG_LEVEL: Literal[
        "TRACE",
        "DEBUG",
        "INFO",
        "SUCCESS",
        "WARNING",
        "ERROR",
        "CRITICAL",
    ]

    ADMIN_USERNAME: str
    ADMIN_PASSWORD: str

    def _check_default_secret(self, var_name: str, value: str | None) -> None:
        if value == "changeme":
            message = (
                f"The value of {var_name} is 'changeme', "
                "for security, please change it, at least for deployments."
            )
            if self.ENVIRONMENT == "local":
                warnings.warn(message, stacklevel=1)
            else:
                raise ValueError(message)

    @model_validator(mode="after")
    def _enforce_non_default_secrets(self) -> Self:
        # create necessary dirs if not already
        os.makedirs(self.LOCAL_STORAGE_DIR, exist_ok=True)
        os.makedirs(self.LOGGING_DIR, exist_ok=True)

        # assert default value was provided
        self._check_default_secret("SECRET_KEY", self.SECRET_KEY)
        self._check_default_secret("POSTGRES_PASSWORD", self.POSTGRES_PASSWORD)
        self._check_default_secret("ADMIN_PASSWORD", self.ADMIN_PASSWORD)

        return self


settings = AppSettings()
