from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.instagram import GraphError
from app.token import REFRESHED_AT_KEY, TOKEN_KEY, ensure_fresh_token


class FakeClient:
    def __init__(self, token="env-token", result=None, error=None):
        self.access_token = token
        self.result = result or ("new-token", 5184000)
        self.error = error
        self.refresh_calls = 0

    def refresh_long_lived_token(self):
        self.refresh_calls += 1
        if self.error:
            raise self.error
        return self.result


def _now() -> datetime:
    return datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


def test_first_run_stores_env_token_without_refresh(settings, db):
    client = FakeClient()

    ensure_fresh_token(settings, db, client, now=_now())

    assert db.get_meta(TOKEN_KEY) == "env-token"
    assert db.get_meta(REFRESHED_AT_KEY) is not None
    assert client.refresh_calls == 0


def test_recent_token_is_not_refreshed(settings, db):
    db.set_meta(TOKEN_KEY, "stored-token")
    db.set_meta(REFRESHED_AT_KEY, (_now() - timedelta(days=1)).isoformat())
    client = FakeClient()

    ensure_fresh_token(settings, db, client, now=_now())

    assert client.access_token == "stored-token"
    assert client.refresh_calls == 0


def test_old_token_is_refreshed_and_saved(settings, db):
    db.set_meta(TOKEN_KEY, "stored-token")
    db.set_meta(REFRESHED_AT_KEY, (_now() - timedelta(days=8)).isoformat())
    client = FakeClient(result=("fresh-token", 5184000))

    ensure_fresh_token(settings, db, client, now=_now())

    assert client.refresh_calls == 1
    assert client.access_token == "fresh-token"
    assert db.get_meta(TOKEN_KEY) == "fresh-token"
    assert db.get_meta("ig_token_expires_in") == "5184000"
    refreshed_at = datetime.fromisoformat(db.get_meta(REFRESHED_AT_KEY))
    assert _now() - refreshed_at < timedelta(minutes=1)


def test_auth_error_does_not_raise_or_destroy_token(settings, db):
    db.set_meta(TOKEN_KEY, "stored-token")
    db.set_meta(REFRESHED_AT_KEY, (_now() - timedelta(days=8)).isoformat())
    client = FakeClient(error=GraphError("Invalid OAuth access token.", code=190))

    ensure_fresh_token(settings, db, client, now=_now())

    assert client.refresh_calls == 1
    assert client.access_token == "stored-token"
    assert db.get_meta(TOKEN_KEY) == "stored-token"
