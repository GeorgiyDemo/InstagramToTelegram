"""Entrypoint: poll Instagram and publish new posts to Telegram."""

from __future__ import annotations

import logging
import signal
import threading

from .config import Settings
from .db import StateDB, utcnow
from .instagram import GraphError, InstagramClient
from .pipeline import Pipeline
from .telegram import TelegramClient
from .token import ensure_fresh_token

log = logging.getLogger(__name__)


def _setup_logging(level: str) -> None:
    """Configure root logging with a simple format."""
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main() -> int:
    """Run the polling loop until SIGTERM or SIGINT."""
    _setup_logging("INFO")
    try:
        settings = Settings.from_env()
    except RuntimeError as exc:
        log.error("Configuration error: %s", exc)
        return 2

    _setup_logging(settings.log_level)
    settings.data_dir.mkdir(parents=True, exist_ok=True)

    db = StateDB(settings.db_path)
    instagram = InstagramClient(
        user_id=settings.instagram_user_id,
        access_token=settings.instagram_access_token,
        api_version=settings.instagram_api_version,
        timeout=settings.request_timeout_seconds,
    )
    ensure_fresh_token(settings, db, instagram)

    telegram = TelegramClient(
        token=settings.telegram_token,
        chat_id=settings.telegram_channel,
        max_photo_bytes=settings.max_photo_bytes,
        max_video_bytes=settings.max_video_bytes,
    )
    pipeline = Pipeline(settings, db, instagram, telegram)

    stop = threading.Event()

    def _handle_signal(signum: int, _frame) -> None:
        """Stop the loop on the next iteration."""
        log.info("Received signal %s, shutting down", signum)
        stop.set()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    log.info(
        "Started: #%s -> %s every %ss (seen posts: %s)",
        settings.hashtag,
        settings.telegram_channel,
        settings.poll_interval_seconds,
        db.seen_count(),
    )

    while not stop.is_set():
        try:
            posted = pipeline.run_once()
            if posted:
                log.info("Published %s new post(s)", posted)
        except GraphError as exc:
            if exc.is_auth_error:
                log.critical("Instagram authorization failed: %s", exc)
            else:
                log.error("Instagram API error: %s", exc)
        except Exception:
            log.exception("Unexpected error during polling")

        settings.heartbeat_path.write_text(utcnow(), encoding="utf-8")
        stop.wait(settings.poll_interval_seconds)

    db.close()
    log.info("Stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
