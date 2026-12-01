import os
import secrets
import time
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    SECRET_KEY: str = ""
    APP_ENV: Literal["development", "production"] = "development"
    ALGORITHM: Literal["HS256", "HS384", "HS512"] = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=480, ge=1, le=1440)
    DATABASE_URL: str = "sqlite:///./promptly.db"
    UPLOAD_DIR: str = "uploads"
    OPENAI_API_KEY: SecretStr = SecretStr("")
    OPENAI_MODEL: str = "gpt-4.1-mini"
    SERPER_API_KEY: SecretStr = SecretStr("")
    FIRECRAWL_API_KEY: SecretStr = SecretStr("")
    SPOONACULAR_API_KEY: SecretStr = SecretStr("")
    GITHUB_TOKEN: SecretStr = SecretStr("")

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )


settings = Settings()
UPLOAD_PATH = BASE_DIR / settings.UPLOAD_DIR
UPLOAD_PATH.mkdir(parents=True, exist_ok=True)

_PLACEHOLDERS = {
    "", "dev-secret-key-change-in-production",
    "change-me-to-a-long-random-string-at-least-32-chars",
}


def _local_secret() -> str:
    # Persist a random development key across hot reloads; uploads is git-ignored.
    path = UPLOAD_PATH / ".promptly-jwt-secret"
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        for _ in range(20):
            key = path.read_text(encoding="utf-8").strip()
            if len(key) >= 32:
                return key
            time.sleep(0.05)
        raise RuntimeError("Local JWT secret file is invalid")
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        key = secrets.token_urlsafe(48)
        stream.write(key)
    return key


if settings.SECRET_KEY.strip() in _PLACEHOLDERS or len(settings.SECRET_KEY.strip()) < 32:
    if settings.APP_ENV == "production":
        raise RuntimeError("Set a strong, unique SECRET_KEY of at least 32 characters for production")
    settings.SECRET_KEY = _local_secret()
