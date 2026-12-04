"""Configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _required(name: str) -> str:
    """Read a required environment variable."""
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Required environment variable {name} is not set")
    return value


def _optional(name: str, default: str) -> str:
    """Read an optional environment variable with a fallback."""
    value = os.getenv(name, "").strip()
    return value or default


def _int(name: str, default: int) -> int:
    """Read an integer environment variable."""
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(f"Environment variable {name} must be an integer") from exc


def _bool(name: str, default: bool) -> bool:
    """Read a boolean environment variable."""
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """Runtime settings for the sender."""

    telegram_token: str
    telegram_channel: str
    instagram_user_id: str
    instagram_access_token: str
    instagram_api_version: str
    hashtag: str
    poll_interval_seconds: int
    initial_backfill_limit: int
    data_dir: Path
    request_timeout_seconds: int
    max_photo_bytes: int
    max_video_bytes: int
    append_permalink: bool
    fallback_to_link: bool
    log_level: str

    @classmethod
    def from_env(cls) -> "Settings":
        """Build settings from the process environment."""
        data_dir = Path(_optional("DATA_DIR", "/data"))
        max_photo_mb = _int("MAX_PHOTO_MB", 10)
        max_video_mb = _int("MAX_VIDEO_MB", 50)
        return cls(
            telegram_token=_required("TELEGRAM_TOKEN"),
            telegram_channel=_required("TELEGRAM_CHANNELNAME"),
            instagram_user_id=_required("IG_USER_ID"),
            instagram_access_token=_required("IG_ACCESS_TOKEN"),
            instagram_api_version=_optional("IG_API_VERSION", "v24.0"),
            hashtag=_required("INSTAGRAM_TAGNAME").lstrip("#"),
            poll_interval_seconds=_int("POLL_INTERVAL_SECONDS", 900),
            initial_backfill_limit=_int("INITIAL_BACKFILL_LIMIT", 0),
            data_dir=data_dir,
            request_timeout_seconds=_int("REQUEST_TIMEOUT_SECONDS", 30),
            max_photo_bytes=max_photo_mb * 1024 * 1024,
            max_video_bytes=max_video_mb * 1024 * 1024,
            append_permalink=_bool("APPEND_PERMALINK", False),
            fallback_to_link=_bool("FALLBACK_TO_LINK", True),
            log_level=_optional("LOG_LEVEL", "INFO").upper(),
        )

    @property
    def db_path(self) -> Path:
        """Path to the SQLite state database."""
        return self.data_dir / "state.sqlite3"

    @property
    def heartbeat_path(self) -> Path:
        """Path to the file touched by every polling cycle."""
        return self.data_dir / "heartbeat"
