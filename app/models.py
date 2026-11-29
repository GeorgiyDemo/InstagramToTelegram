"""Normalized representation of an Instagram post."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Asset:
    """A single downloadable photo or video."""

    url: str
    is_video: bool
    thumbnail_url: str | None = None


@dataclass(frozen=True)
class MediaItem:
    """One Instagram post, possibly a carousel with several assets."""

    id: str
    permalink: str
    timestamp: str
    caption: str = ""
    assets: tuple[Asset, ...] = field(default_factory=tuple)


def _asset_from_node(node: dict[str, Any]) -> Asset | None:
    """Build an asset from a Graph API media node."""
    url = node.get("media_url")
    if not url:
        # Graph API omits media_url for reels with disabled downloads
        # or with copyrighted audio.
        return None
    is_video = node.get("media_type") == "VIDEO"
    return Asset(
        url=url,
        is_video=is_video,
        thumbnail_url=node.get("thumbnail_url") or None,
    )


def media_from_node(node: dict[str, Any]) -> MediaItem:
    """Convert a Graph API media object into a MediaItem."""
    children = (node.get("children") or {}).get("data") or []
    if children:
        assets = tuple(a for a in (_asset_from_node(child) for child in children) if a)
    else:
        asset = _asset_from_node(node)
        assets = (asset,) if asset else ()

    return MediaItem(
        id=str(node["id"]),
        permalink=node.get("permalink") or "",
        timestamp=node.get("timestamp") or "",
        caption=node.get("caption") or "",
        assets=assets,
    )
