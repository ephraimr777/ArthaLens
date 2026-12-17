"""Backend settings, read from environment variables (12-factor style)."""
import os
import secrets
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    secret_key: str = os.environ.get("ARTHALENS_SECRET_KEY") or secrets.token_urlsafe(32)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = int(os.environ.get("ARTHALENS_TOKEN_MINUTES", "60"))
    max_upload_bytes: int = 50 * 1024 * 1024
    cors_origins: tuple = tuple(
        o.strip()
        for o in os.environ.get("ARTHALENS_CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")
        if o.strip()
    )


def get_settings() -> Settings:
    return Settings()


# NOTE: if ARTHALENS_SECRET_KEY is unset, a random key is generated per process,
# so tokens stop working after a restart. Always set it in production.
