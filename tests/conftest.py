from __future__ import annotations

from dataclasses import replace

import pytest

from app.config import Settings
from app.db import StateDB


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        telegram_token="123:test",
        telegram_channel="@test_channel",
        instagram_user_id="17841400000000000",
        instagram_access_token="env-token",
        instagram_api_version="v24.0",
        hashtag="testtag",
        poll_interval_seconds=900,
        initial_backfill_limit=0,
        data_dir=tmp_path,
        request_timeout_seconds=30,
        max_photo_bytes=10 * 1024 * 1024,
        max_video_bytes=50 * 1024 * 1024,
        append_permalink=False,
        fallback_to_link=True,
        log_level="INFO",
    )


@pytest.fixture
def with_backfill(settings):
    def _make(limit: int) -> Settings:
        return replace(settings, initial_backfill_limit=limit)

    return _make


@pytest.fixture
def db(tmp_path):
    database = StateDB(tmp_path / "state.sqlite3")
    yield database
    database.close()
