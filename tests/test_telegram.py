from __future__ import annotations

import json

import pytest
import requests

from app.models import Asset, MediaItem
from app.telegram import MediaUnavailable, TelegramClient, build_caption


class FakeStreamResponse:
    def __init__(self, chunks, headers=None, status_code=200):
        self._chunks = chunks
        self.headers = headers or {}
        self.status_code = status_code

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def iter_content(self, chunk_size=1):
        yield from self._chunks


class FakeResponse:
    def __init__(self, payload=None):
        self._payload = payload or {"ok": True}
        self.status_code = 200

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, stream_factory=None, post_payload=None):
        self.stream_factory = stream_factory
        self.post_payload = post_payload or {"ok": True}
        self.calls = []

    def get(self, url, stream=False, timeout=None):
        self.calls.append(("get", url))
        return self.stream_factory()

    def post(self, url, data=None, files=None, timeout=None):
        self.calls.append(("post", url, data, files))
        return FakeResponse(self.post_payload)


def _item(*assets: Asset) -> MediaItem:
    return MediaItem(
        id="1",
        permalink="https://instagram.com/p/1/",
        timestamp="2026-01-01T00:00:00+0000",
        assets=assets,
    )


def _client(session: FakeSession, **kwargs) -> TelegramClient:
    return TelegramClient("123:test", "@channel", session=session, **kwargs)


def _post_calls(session: FakeSession) -> list:
    return [call for call in session.calls if call[0] == "post"]


def test_caption_is_truncated_to_telegram_limit():
    caption = build_caption("x" * 5000)

    assert len(caption) == 1024
    assert caption.endswith("...")


def test_caption_appends_permalink_when_enabled():
    caption = build_caption("hi", "https://instagram.com/p/1/", True)

    assert caption == "hi\n\nhttps://instagram.com/p/1/"


def test_single_photo_is_uploaded_as_file():
    session = FakeSession(
        stream_factory=lambda: FakeStreamResponse(
            [b"jpeg-bytes"], {"Content-Type": "image/jpeg"}
        )
    )
    client = _client(session)

    client.publish(_item(Asset("https://cdn/1.jpg", is_video=False)), "caption")

    post = _post_calls(session)[0]
    assert post[1].endswith("/sendPhoto")
    assert post[2]["caption"] == "caption"
    assert "photo" in post[3]


def test_single_video_is_uploaded_with_streaming():
    session = FakeSession(
        stream_factory=lambda: FakeStreamResponse(
            [b"mp4-bytes"], {"Content-Type": "video/mp4"}
        )
    )
    client = _client(session)

    client.publish(_item(Asset("https://cdn/1.mp4", is_video=True)), "")

    post = _post_calls(session)[0]
    assert post[1].endswith("/sendVideo")
    assert post[2]["supports_streaming"] == "true"
    assert "video" in post[3]


def test_carousel_is_published_as_media_group():
    session = FakeSession(
        stream_factory=lambda: FakeStreamResponse(
            [b"image"], {"Content-Type": "image/jpeg"}
        )
    )
    client = _client(session)
    item = _item(
        Asset("https://cdn/1.jpg", is_video=False),
        Asset("https://cdn/2.jpg", is_video=False),
    )

    client.publish(item, "carousel")

    post = _post_calls(session)[0]
    assert post[1].endswith("/sendMediaGroup")
    media = json.loads(post[2]["media"])
    assert [entry["type"] for entry in media] == ["photo", "photo"]
    assert media[0]["caption"] == "carousel"
    assert set(post[3]) == {"f0", "f1"}


def test_oversized_file_is_rejected():
    session = FakeSession(
        stream_factory=lambda: FakeStreamResponse(
            [b"12345"], {"Content-Type": "image/jpeg"}
        )
    )
    client = _client(session, max_photo_bytes=3)

    with pytest.raises(MediaUnavailable):
        client.publish(_item(Asset("https://cdn/1.jpg", is_video=False)), "")


def test_post_without_assets_is_rejected():
    session = FakeSession(stream_factory=lambda: None)
    client = _client(session)

    with pytest.raises(MediaUnavailable):
        client.publish(_item(), "")
