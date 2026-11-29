"""Telegram Bot API client: media download and channel publishing."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass

import requests

log = logging.getLogger(__name__)

TELEGRAM_URL = "https://api.telegram.org/bot{token}/{method}"
CAPTION_LIMIT = 1024
MAX_MEDIA_GROUP = 10


class TelegramError(RuntimeError):
    """Telegram Bot API returned an error."""

    def __init__(self, message: str, code: int | None = None) -> None:
        """Store the Bot API error details."""
        super().__init__(message)
        self.code = code


class MediaUnavailable(RuntimeError):
    """Media cannot be downloaded or is too large to upload."""


@dataclass(frozen=True)
class Downloaded:
    """Bytes of one downloaded media file."""

    content: bytes
    mime: str
    is_video: bool

    @property
    def size(self) -> int:
        """Return the payload size in bytes."""
        return len(self.content)


def build_caption(
    text: str,
    permalink: str = "",
    append_permalink: bool = False,
) -> str:
    """Prepare a caption that fits Telegram limits."""
    caption = (text or "").strip()
    if append_permalink and permalink:
        caption = f"{caption}\n\n{permalink}".strip()
    if len(caption) > CAPTION_LIMIT:
        caption = caption[: CAPTION_LIMIT - 3].rstrip() + "..."
    return caption


class TelegramClient:
    """Publishes Instagram posts to a Telegram channel."""

    def __init__(
        self,
        token: str,
        chat_id: str,
        timeout: int = 120,
        max_photo_bytes: int = 10 * 1024 * 1024,
        max_video_bytes: int = 50 * 1024 * 1024,
        max_total_bytes: int = 100 * 1024 * 1024,
        session: requests.Session | None = None,
    ) -> None:
        """Create a client for one Telegram bot and chat."""
        self.chat_id = chat_id
        self.timeout = timeout
        self.max_photo_bytes = max_photo_bytes
        self.max_video_bytes = max_video_bytes
        self.max_total_bytes = max_total_bytes
        self._session = session or requests.Session()
        self._base_url = TELEGRAM_URL.format(token=token, method="{method}")

    def _url(self, method: str) -> str:
        """Build a Bot API method URL."""
        return self._base_url.format(method=method)

    def _call(
        self,
        method: str,
        data: dict[str, str] | None = None,
        files: dict[str, tuple[str, bytes, str]] | None = None,
    ) -> dict:
        """Call a Bot API method, retrying transient errors."""
        payload = dict(data or {})
        for attempt in range(1, 4):
            try:
                response = self._session.post(
                    self._url(method),
                    data=payload,
                    files=files,
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:
                if attempt == 3:
                    raise TelegramError(f"{method}: {exc}") from exc
                time.sleep(2**attempt)
                continue

            try:
                body = response.json()
            except ValueError:
                body = {}

            if body.get("ok"):
                return body

            description = body.get("description") or f"HTTP {response.status_code}"
            error_code = body.get("error_code") or response.status_code
            retry_after = (body.get("parameters") or {}).get("retry_after")

            transient = error_code == 429 or (
                isinstance(error_code, int) and error_code >= 500
            )
            if transient and attempt < 3:
                delay = min(int(retry_after or 2**attempt), 60)
                log.warning(
                    "%s failed (%s), retrying in %ss", method, description, delay
                )
                time.sleep(delay)
                continue

            raise TelegramError(f"{method}: {description}", code=error_code)

        raise TelegramError(f"{method}: retries exhausted")

    def _download(self, asset) -> Downloaded:
        """Download one asset, enforcing its size limit."""
        limit = self.max_video_bytes if asset.is_video else self.max_photo_bytes
        try:
            with self._session.get(
                asset.url, stream=True, timeout=(10, 60)
            ) as response:
                response.raise_for_status()
                declared = response.headers.get("Content-Length")
                if declared and int(declared) > limit:
                    raise MediaUnavailable(
                        f"file is {declared} bytes, limit is {limit}"
                    )
                chunks = []
                total = 0
                for chunk in response.iter_content(chunk_size=65536):
                    total += len(chunk)
                    if total > limit:
                        raise MediaUnavailable(f"file exceeds {limit} bytes")
                    chunks.append(chunk)
                mime = (
                    (response.headers.get("Content-Type") or "")
                    .split(";")[0]
                    .strip()
                )
        except requests.RequestException as exc:
            raise MediaUnavailable(f"download failed: {exc}") from exc

        if not chunks:
            raise MediaUnavailable("empty response")
        if not mime or mime == "application/octet-stream":
            mime = "video/mp4" if asset.is_video else "image/jpeg"
        return Downloaded(content=b"".join(chunks), mime=mime, is_video=asset.is_video)

    def publish(self, item, caption: str) -> None:
        """Download the post media and publish it to the channel."""
        assets = item.assets[:MAX_MEDIA_GROUP]
        if not assets:
            raise MediaUnavailable("post has no downloadable media")

        downloaded: list[Downloaded] = []
        total = 0
        for asset in assets:
            try:
                blob = self._download(asset)
            except MediaUnavailable as exc:
                log.warning("Skipping asset of %s: %s", item.permalink, exc)
                continue
            if total + blob.size > self.max_total_bytes:
                log.warning(
                    "Skipping asset of %s: upload budget exceeded", item.permalink
                )
                continue
            total += blob.size
            downloaded.append(blob)

        if not downloaded:
            raise MediaUnavailable("no asset could be downloaded")

        if len(downloaded) == 1:
            self._send_single(downloaded[0], caption)
        else:
            self._send_group(downloaded, caption)

    def _send_single(self, blob: Downloaded, caption: str) -> None:
        """Upload one photo or video."""
        if blob.is_video:
            data = {
                "chat_id": self.chat_id,
                "supports_streaming": "true",
            }
            files = {"video": ("video.mp4", blob.content, blob.mime)}
            if caption:
                data["caption"] = caption
            self._call("sendVideo", data=data, files=files)
        else:
            data = {"chat_id": self.chat_id}
            files = {"photo": ("photo.jpg", blob.content, blob.mime)}
            if caption:
                data["caption"] = caption
            self._call("sendPhoto", data=data, files=files)

    def _send_group(self, blobs: list[Downloaded], caption: str) -> None:
        """Upload several assets as a media group."""
        media = []
        files: dict[str, tuple[str, bytes, str]] = {}
        for index, blob in enumerate(blobs):
            key = f"f{index}"
            entry: dict[str, object] = {
                "type": "video" if blob.is_video else "photo",
                "media": f"attach://{key}",
            }
            if index == 0 and caption:
                entry["caption"] = caption
            if blob.is_video:
                entry["supports_streaming"] = True
            media.append(entry)
            filename = f"file{index}.mp4" if blob.is_video else f"file{index}.jpg"
            files[key] = (filename, blob.content, blob.mime)
        self._call(
            "sendMediaGroup",
            data={"chat_id": self.chat_id, "media": json.dumps(media)},
            files=files,
        )

    def send_text(self, text: str) -> None:
        """Send a plain text message to the channel."""
        self._call(
            "sendMessage",
            data={
                "chat_id": self.chat_id,
                "text": text[:4096],
                "disable_web_page_preview": "false",
            },
        )
