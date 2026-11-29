from __future__ import annotations

from app.models import media_from_node


def test_image_node():
    item = media_from_node(
        {
            "id": "1",
            "media_type": "IMAGE",
            "media_url": "https://cdn/1.jpg",
            "caption": "hello",
            "permalink": "https://instagram.com/p/1/",
            "timestamp": "2026-01-01T00:00:00+0000",
        }
    )

    assert item.id == "1"
    assert item.caption == "hello"
    assert len(item.assets) == 1
    assert item.assets[0].url == "https://cdn/1.jpg"
    assert item.assets[0].is_video is False


def test_video_node():
    item = media_from_node(
        {
            "id": "2",
            "media_type": "VIDEO",
            "media_url": "https://cdn/2.mp4",
            "thumbnail_url": "https://cdn/2.jpg",
            "timestamp": "2026-01-01T00:00:00+0000",
        }
    )

    assert len(item.assets) == 1
    assert item.assets[0].is_video is True
    assert item.assets[0].thumbnail_url == "https://cdn/2.jpg"


def test_video_without_media_url_has_no_assets():
    item = media_from_node(
        {
            "id": "3",
            "media_type": "VIDEO",
            "media_url": None,
            "timestamp": "2026-01-01T00:00:00+0000",
        }
    )

    assert item.assets == ()


def test_carousel_skips_children_without_media():
    item = media_from_node(
        {
            "id": "4",
            "media_type": "CAROUSEL_ALBUM",
            "timestamp": "2026-01-01T00:00:00+0000",
            "children": {
                "data": [
                    {
                        "id": "4-1",
                        "media_type": "IMAGE",
                        "media_url": "https://cdn/4-1.jpg",
                    },
                    {"id": "4-2", "media_type": "VIDEO", "media_url": None},
                    {
                        "id": "4-3",
                        "media_type": "VIDEO",
                        "media_url": "https://cdn/4-3.mp4",
                    },
                ]
            },
        }
    )

    assert [asset.url for asset in item.assets] == [
        "https://cdn/4-1.jpg",
        "https://cdn/4-3.mp4",
    ]
    assert [asset.is_video for asset in item.assets] == [False, True]


def test_missing_caption_becomes_empty_string():
    item = media_from_node({"id": "5", "media_type": "IMAGE"})

    assert item.caption == ""
    assert item.permalink == ""
