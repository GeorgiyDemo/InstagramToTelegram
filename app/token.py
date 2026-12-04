"""Keep the long-lived Instagram access token alive."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from .config import Settings
from .db import StateDB, utcnow
from .instagram import GraphError, InstagramClient

log = logging.getLogger(__name__)

# Long-lived tokens live for 60 days and can be refreshed once they are
# at least 24 hours old. Refresh weekly to leave room for failures.
REFRESH_INTERVAL = timedelta(days=7)
TOKEN_KEY = "ig_access_token"
REFRESHED_AT_KEY = "ig_token_refreshed_at"


def ensure_fresh_token(
    settings: Settings,
    db: StateDB,
    client: InstagramClient,
    now: datetime | None = None,
) -> None:
    """Load the stored token and refresh it when it gets old."""
    stored = db.get_meta(TOKEN_KEY)
    if stored:
        client.access_token = stored
    else:
        # First start: remember the token from the environment as current.
        db.set_meta(TOKEN_KEY, settings.instagram_access_token)
        db.set_meta(REFRESHED_AT_KEY, utcnow())
        return

    current = now or datetime.now(timezone.utc)
    refreshed_at_raw = db.get_meta(REFRESHED_AT_KEY)
    try:
        refreshed_at = (
            datetime.fromisoformat(refreshed_at_raw) if refreshed_at_raw else None
        )
    except ValueError:
        refreshed_at = None

    if refreshed_at and current - refreshed_at < REFRESH_INTERVAL:
        return

    try:
        token, expires_in = client.refresh_long_lived_token()
    except GraphError as exc:
        if exc.is_auth_error:
            log.error(
                "Instagram token is invalid and cannot be refreshed (%s). "
                "Generate a new IG_ACCESS_TOKEN.",
                exc,
            )
        else:
            log.warning("Instagram token refresh failed: %s", exc)
        return

    db.set_meta(TOKEN_KEY, token)
    db.set_meta(REFRESHED_AT_KEY, utcnow())
    db.set_meta("ig_token_expires_in", str(expires_in))
    client.access_token = token
    log.info("Instagram token refreshed, valid for %s days", expires_in // 86400)
