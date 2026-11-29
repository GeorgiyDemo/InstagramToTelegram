"""Minimal client for the official Instagram Graph API."""

from __future__ import annotations

import logging
from typing import Any

import requests

log = logging.getLogger(__name__)

GRAPH_URL = "https://graph.facebook.com/{version}/{path}"

MEDIA_FIELDS = (
    "id,media_type,media_url,thumbnail_url,caption,permalink,timestamp,"
    "children{id,media_type,media_url,thumbnail_url}"
)


class GraphError(RuntimeError):
    """Error returned by the Graph API."""

    def __init__(
        self,
        message: str,
        code: int | None = None,
        subcode: int | None = None,
        fbtrace_id: str | None = None,
    ) -> None:
        """Store the Graph API error details."""
        super().__init__(message)
        self.code = code
        self.subcode = subcode
        self.fbtrace_id = fbtrace_id

    @property
    def is_auth_error(self) -> bool:
        """True when the access token is invalid or expired."""
        return self.code in {102, 190}

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "GraphError":
        """Build an error from a Graph API error object."""
        return cls(
            message=payload.get("message", "unknown Graph API error"),
            code=payload.get("code"),
            subcode=payload.get("error_subcode"),
            fbtrace_id=payload.get("fbtrace_id"),
        )


class InstagramClient:
    """Wrapper around the two Graph API calls the sender needs."""

    def __init__(
        self,
        user_id: str,
        access_token: str,
        api_version: str = "v24.0",
        timeout: int = 30,
        session: requests.Session | None = None,
    ) -> None:
        """Create a client for one Instagram account."""
        self.user_id = user_id
        self.access_token = access_token
        self.api_version = api_version
        self.timeout = timeout
        self._session = session or requests.Session()

    def _url(self, path: str) -> str:
        """Build a versioned Graph API URL."""
        return GRAPH_URL.format(version=self.api_version, path=path.lstrip("/"))

    def _get(self, path: str, **params: Any) -> dict[str, Any]:
        """Perform a GET request and return the JSON payload."""
        params.setdefault("access_token", self.access_token)
        response = self._session.get(
            self._url(path), params=params, timeout=self.timeout
        )
        try:
            payload = response.json()
        except ValueError as exc:
            raise GraphError(
                f"Graph API returned non-JSON response (HTTP {response.status_code})"
            ) from exc
        if "error" in payload:
            raise GraphError.from_payload(payload["error"])
        return payload

    def search_hashtag(self, name: str) -> str:
        """Return the Graph API id of a hashtag."""
        payload = self._get("ig_hashtag_search", user_id=self.user_id, q=name)
        data = payload.get("data") or []
        if not data:
            raise GraphError(f"Hashtag #{name} was not found")
        return str(data[0]["id"])

    def recent_media(self, hashtag_id: str, limit: int = 50) -> list[dict[str, Any]]:
        """Return media published with the hashtag during the last 24 hours."""
        payload = self._get(
            f"{hashtag_id}/recent_media",
            user_id=self.user_id,
            fields=MEDIA_FIELDS,
            limit=limit,
        )
        return list(payload.get("data") or [])

    def refresh_long_lived_token(self) -> tuple[str, int]:
        """Exchange the current long-lived token for a fresh one.

        Returns the new token and its lifetime in seconds.
        """
        payload = self._get("refresh_access_token", grant_type="ig_refresh_token")
        token = payload.get("access_token")
        expires_in = payload.get("expires_in")
        if not token or not expires_in:
            raise GraphError("Unexpected refresh_access_token response")
        return str(token), int(expires_in)
