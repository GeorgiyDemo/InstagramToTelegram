#!/usr/bin/env python3
"""Check the Instagram Graph API credentials used by the sender.

Usage:
    python3 scripts/check_graph.py [ENV_FILE]

Reads IG_USER_ID, IG_ACCESS_TOKEN, IG_API_VERSION and INSTAGRAM_TAGNAME from the
environment or from ENV_FILE (default: .env), then verifies the account, the
hashtag lookup and the recent media call.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

GRAPH = "https://graph.facebook.com/{version}/{path}"

MEDIA_FIELDS = (
    "id,media_type,media_url,caption,permalink,timestamp,"
    "children{id,media_type,media_url}"
)


def load_env(path: Path) -> dict[str, str]:
    """Read simple KEY=VALUE pairs from a file."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def call(version: str, path: str, params: dict[str, str]) -> dict:
    """Perform a Graph API GET request."""
    url = GRAPH.format(version=version, path=path.lstrip("/"))
    url += "?" + urllib.parse.urlencode(params)
    try:
        # GRAPH is a fixed https:// URL, the scheme cannot be file://.
        with urllib.request.urlopen(url, timeout=30) as resp:  # skipcq: BAN-B310
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = {"error": {"message": raw or str(exc)}}
        raise RuntimeError(
            json.dumps(payload.get("error", payload), ensure_ascii=False)
        )


def mask(token: str) -> str:
    """Hide most of a secret for logs."""
    if len(token) <= 10:
        return "***"
    return f"{token[:6]}...{token[-4:]}"


def main() -> int:
    """Run the credential checks."""
    parser = argparse.ArgumentParser()
    parser.add_argument("env_file", nargs="?", default=".env")
    args = parser.parse_args()

    env = load_env(Path(args.env_file))
    for key, value in env.items():
        os.environ.setdefault(key, value)

    user_id = os.getenv("IG_USER_ID", "").strip()
    token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    version = os.getenv("IG_API_VERSION", "v24.0").strip() or "v24.0"
    tag = os.getenv("INSTAGRAM_TAGNAME", "").strip().lstrip("#")

    missing = [name for name, value in
               (("IG_USER_ID", user_id), ("IG_ACCESS_TOKEN", token),
                ("INSTAGRAM_TAGNAME", tag)) if not value]
    if missing:
        print(f"missing variables: {', '.join(missing)}", file=sys.stderr)
        return 2

    print(f"API {version}, IG_USER_ID={user_id}, token={mask(token)}, tag=#{tag}")

    try:
        account = call(
            version,
            user_id,
            {"fields": "username,name", "access_token": token},
        )
        print(f"account: @{account.get('username')} ({account.get('name')})")

        found = call(
            version,
            "ig_hashtag_search",
            {"user_id": user_id, "q": tag, "access_token": token},
        )
        data = found.get("data") or []
        if not data:
            print("hashtag was not found", file=sys.stderr)
            return 1
        hashtag_id = data[0]["id"]
        print(f"hashtag id: {hashtag_id}")

        media = call(
            version,
            f"{hashtag_id}/recent_media",
            {
                "user_id": user_id,
                "fields": MEDIA_FIELDS,
                "limit": "50",
                "access_token": token,
            },
        )
        items = media.get("data") or []
        print(f"recent media in the last 24h: {len(items)}")
        for item in items[:5]:
            print(f"  {item.get('media_type')}: {item.get('permalink')}")
    except RuntimeError as exc:
        print(f"Graph API error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
