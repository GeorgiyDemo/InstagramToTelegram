"""Polling pipeline: fetch new hashtag media and publish it."""

from __future__ import annotations

import logging

from .config import Settings
from .db import StateDB
from .instagram import InstagramClient
from .models import MediaItem, media_from_node
from .telegram import MediaUnavailable, TelegramClient, build_caption

log = logging.getLogger(__name__)


class Pipeline:
    """One polling cycle of the sender."""

    def __init__(
        self,
        settings: Settings,
        db: StateDB,
        instagram: InstagramClient,
        telegram: TelegramClient,
    ) -> None:
        """Store the dependencies of the pipeline."""
        self.settings = settings
        self.db = db
        self.instagram = instagram
        self.telegram = telegram

    def run_once(self) -> int:
        """Publish new posts and return how many were sent."""
        hashtag_id = self._hashtag_id()
        nodes = self.instagram.recent_media(hashtag_id)
        items = sorted(
            (media_from_node(node) for node in nodes),
            key=lambda item: item.timestamp,
        )

        if self.db.get_meta("initialized") != "1":
            self._initialize(items)
            self.db.set_meta("initialized", "1")
            return 0

        posted = 0
        for item in items:
            if self.db.is_seen(item.id):
                continue
            self._publish(item)
            posted += 1
        return posted

    def _hashtag_id(self) -> str:
        """Return the cached hashtag id or resolve it once."""
        key = f"hashtag_id:{self.settings.hashtag}"
        cached = self.db.get_meta(key)
        if cached:
            return cached
        hashtag_id = self.instagram.search_hashtag(self.settings.hashtag)
        self.db.set_meta(key, hashtag_id)
        log.info("Resolved hashtag #%s to id %s", self.settings.hashtag, hashtag_id)
        return hashtag_id

    def _initialize(self, items: list[MediaItem]) -> None:
        """Handle the very first cycle without flooding the channel."""
        limit = max(0, self.settings.initial_backfill_limit)
        to_post = items[-limit:] if limit else []
        to_post_ids = {item.id for item in to_post}

        for item in items:
            if item.id not in to_post_ids:
                self.db.mark_seen(item.id, item.permalink)
        for item in to_post:
            self._publish(item)

        log.info(
            "First run: %s post(s) marked as seen, %s published",
            len(items) - len(to_post_ids),
            len(to_post_ids),
        )

    def _publish(self, item: MediaItem) -> None:
        """Publish one post and record it as seen."""
        caption = build_caption(
            item.caption,
            item.permalink,
            self.settings.append_permalink,
        )
        try:
            self.telegram.publish(item, caption)
            log.info("Published %s", item.permalink or item.id)
        except MediaUnavailable as exc:
            log.warning("Media unavailable for %s: %s", item.permalink or item.id, exc)
            if self.settings.fallback_to_link:
                self.telegram.send_text(self._fallback_text(item))
        self.db.mark_seen(item.id, item.permalink)

    @staticmethod
    def _fallback_text(item: MediaItem) -> str:
        """Compose a text message for a post without downloadable media."""
        caption = item.caption.strip()
        if caption:
            return f"New Instagram post\n\n{caption[:800]}\n\n{item.permalink}".strip()
        return f"New Instagram post: {item.permalink}".strip()
