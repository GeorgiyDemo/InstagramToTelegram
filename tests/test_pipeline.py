from __future__ import annotations

import pytest

from app.pipeline import Pipeline
from app.telegram import MediaUnavailable, TelegramError


def graph_node(
    media_id: str,
    timestamp: str,
    *,
    caption: str = "",
    media_url: str = "https://cdn.example/photo.jpg",
    media_type: str = "IMAGE",
    permalink: str = "",
    children: list[dict] | None = None,
) -> dict:
    node = {
        "id": media_id,
        "media_type": media_type,
        "media_url": media_url,
        "thumbnail_url": media_url,
        "caption": caption,
        "permalink": permalink or f"https://www.instagram.com/p/{media_id}/",
        "timestamp": timestamp,
    }
    if media_type == "CAROUSEL_ALBUM":
        node.pop("media_url")
        node.pop("thumbnail_url")
        node["children"] = {"data": children or []}
    return node


class FakeInstagram:
    def __init__(self, nodes):
        self.nodes = nodes
        self.search_calls = 0

    def search_hashtag(self, name):
        self.search_calls += 1
        return "hashtag-id"

    def recent_media(self, hashtag_id, limit=50):
        assert hashtag_id == "hashtag-id"
        return list(self.nodes)


class FakeTelegram:
    def __init__(self, unavailable=(), fail_ids=()):
        self.published = []
        self.texts = []
        self.unavailable = set(unavailable)
        self.fail_ids = set(fail_ids)

    def publish(self, item, caption):
        if item.id in self.fail_ids:
            raise TelegramError("boom")
        if item.id in self.unavailable:
            raise MediaUnavailable("no media")
        self.published.append((item.id, caption))

    def send_text(self, text):
        self.texts.append(text)


def test_first_run_marks_everything_seen(settings, db):
    nodes = [
        graph_node("1", "2026-01-01T10:00:00+0000"),
        graph_node("2", "2026-01-01T11:00:00+0000"),
        graph_node("3", "2026-01-01T12:00:00+0000"),
    ]
    instagram = FakeInstagram(nodes)
    telegram = FakeTelegram()

    posted = Pipeline(settings, db, instagram, telegram).run_once()

    assert posted == 0
    assert telegram.published == []
    assert db.seen_count() == 3
    assert db.get_meta("initialized") == "1"


def test_initial_backfill_posts_only_latest(with_backfill, db):
    settings = with_backfill(2)
    nodes = [
        graph_node("1", "2026-01-01T10:00:00+0000"),
        graph_node("2", "2026-01-01T11:00:00+0000"),
        graph_node("3", "2026-01-01T12:00:00+0000"),
    ]
    telegram = FakeTelegram()

    Pipeline(settings, db, FakeInstagram(nodes), telegram).run_once()

    assert [media_id for media_id, _ in telegram.published] == ["2", "3"]
    assert db.seen_count() == 3


def test_second_run_publishes_only_new_posts(settings, db):
    nodes = [graph_node("1", "2026-01-01T10:00:00+0000")]
    instagram = FakeInstagram(nodes)
    telegram = FakeTelegram()
    pipeline = Pipeline(settings, db, instagram, telegram)
    pipeline.run_once()

    nodes.append(graph_node("2", "2026-01-01T11:00:00+0000"))
    posted = pipeline.run_once()

    assert posted == 1
    assert [media_id for media_id, _ in telegram.published] == ["2"]


def test_duplicate_media_is_never_posted_twice(settings, db):
    nodes = [graph_node("1", "2026-01-01T10:00:00+0000")]
    telegram = FakeTelegram()
    pipeline = Pipeline(settings, db, FakeInstagram(nodes), telegram)
    pipeline.run_once()
    pipeline.run_once()
    pipeline.run_once()

    assert telegram.published == []


def test_posts_are_published_in_chronological_order(settings, db):
    nodes = [
        graph_node("3", "2026-01-01T12:00:00+0000"),
        graph_node("1", "2026-01-01T10:00:00+0000"),
        graph_node("2", "2026-01-01T11:00:00+0000"),
    ]
    telegram = FakeTelegram()
    instagram = FakeInstagram([])
    pipeline = Pipeline(settings, db, instagram, telegram)
    pipeline.run_once()  # initialization
    instagram.nodes = nodes

    pipeline.run_once()

    assert [media_id for media_id, _ in telegram.published] == ["1", "2", "3"]


def test_missing_media_falls_back_to_link(settings, db):
    nodes = [
        graph_node("1", "2026-01-01T10:00:00+0000", media_url="", media_type="IMAGE"),
    ]
    nodes[0]["media_url"] = None
    telegram = FakeTelegram(unavailable={"1"})
    instagram = FakeInstagram([])
    pipeline = Pipeline(settings, db, instagram, telegram)
    pipeline.run_once()  # initialization
    instagram.nodes = nodes

    pipeline.run_once()

    assert telegram.published == []
    assert len(telegram.texts) == 1
    assert "instagram.com/p/1" in telegram.texts[0]
    assert db.seen_count() == 1


def test_telegram_failure_leaves_post_unseen(settings, db):
    nodes = [graph_node("1", "2026-01-01T10:00:00+0000")]
    telegram = FakeTelegram(fail_ids={"1"})
    instagram = FakeInstagram([])
    pipeline = Pipeline(settings, db, instagram, telegram)
    pipeline.run_once()  # initialization
    instagram.nodes = nodes

    with pytest.raises(TelegramError):
        pipeline.run_once()

    assert db.seen_count() == 0


def test_hashtag_id_is_cached(settings, db):
    instagram = FakeInstagram([])
    pipeline = Pipeline(settings, db, instagram, FakeTelegram())

    pipeline.run_once()
    pipeline.run_once()

    assert instagram.search_calls == 1
    assert db.get_meta("hashtag_id:testtag") == "hashtag-id"
