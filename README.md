# Instagram hashtag → Telegram channel

Publishes new Instagram posts that use a hashtag to a Telegram channel.

The original version (2017–2020) scraped `instagram.com/explore/tags/...` and read
`window._sharedData`. Instagram removed that endpoint and now requires a login for
hashtag pages, so scraping no longer works. This version uses the official
**Instagram Graph API** instead.

## How it works

Every `POLL_INTERVAL_SECONDS` the sender:

1. asks the Graph API for media published with the hashtag during the last 24 hours;
2. filters out ids already stored in SQLite (`/data/state.sqlite3`);
3. downloads new photos and videos and uploads them to Telegram as files;
4. marks the posts as published.

Media is uploaded rather than passed to Telegram by URL: Instagram CDN links are
signed, expire quickly and are often blocked for third-party fetchers.

Carousels are published as a media group (up to 10 items). Posts with several
images are sent oldest first, so the channel keeps chronological order. If a post
has no downloadable media (a reel with disabled downloads or copyrighted audio),
the sender posts a link to it when `FALLBACK_TO_LINK=true`.

The long-lived Instagram token is refreshed automatically every 7 days and stored
in SQLite, so container restarts do not lose it.

## Requirements

- An Instagram account of type **Business** or **Creator**, connected to a
  Facebook Page.
- A Meta app with the **Instagram Public Content Access** feature enabled, and the
  `instagram_basic`, `pages_show_list`, `pages_read_engagement` permissions.
- A Telegram bot that is an administrator of the target channel with the right to
  post messages.

### Getting the credentials

1. Create an app at <https://developers.facebook.com/apps/> and add the Instagram
   product.
2. Request the `Instagram Public Content Access` feature (App Review). Without it
   the hashtag endpoints return a permission error.
3. Find the Instagram business account id:

   ```console
   curl "https://graph.facebook.com/v24.0/me/accounts?access_token=USER_TOKEN"
   curl "https://graph.facebook.com/v24.0/PAGE_ID?fields=instagram_business_account&access_token=USER_TOKEN"
   ```

   The `id` inside `instagram_business_account` is `IG_USER_ID`.
4. Get a short-lived user token with the permissions above, then exchange it for a
   long-lived one (60 days):

   ```console
   curl "https://graph.facebook.com/v24.0/oauth/access_token?grant_type=fb_exchange_token&client_id=APP_ID&client_secret=APP_SECRET&fb_exchange_token=SHORT_LIVED_TOKEN"
   ```

   The returned `access_token` is `IG_ACCESS_TOKEN`. The sender refreshes it
   automatically from then on.
5. Create a bot with [@BotFather](https://t.me/BotFather), add it to the channel as
   an administrator, and put its token into `TELEGRAM_TOKEN`.

## Configuration

Copy `.env.example` to `.env` and fill it in.

| Variable | Default | Description |
| --- | --- | --- |
| `TELEGRAM_TOKEN` | — | Bot token from @BotFather |
| `TELEGRAM_CHANNELNAME` | — | Channel username (`@name`) or numeric id |
| `IG_USER_ID` | — | Instagram business account id |
| `IG_ACCESS_TOKEN` | — | Long-lived Instagram user access token |
| `IG_API_VERSION` | `v24.0` | Graph API version |
| `INSTAGRAM_TAGNAME` | — | Hashtag without `#` |
| `POLL_INTERVAL_SECONDS` | `900` | Polling interval |
| `INITIAL_BACKFILL_LIMIT` | `0` | How many of the latest posts to publish on the very first run; `0` marks everything as seen without posting |
| `APPEND_PERMALINK` | `false` | Append the Instagram link to the caption |
| `FALLBACK_TO_LINK` | `true` | Post a link when media cannot be downloaded |
| `MAX_PHOTO_MB` / `MAX_VIDEO_MB` | `10` / `50` | Telegram Bot API upload limits |
| `LOG_LEVEL` | `INFO` | Logging level |

## Run

```console
docker compose up -d --build
docker compose logs -f sender
```

State lives in the `ig2tg-state` Docker volume (SQLite database and a heartbeat
file). The container runs with a read-only root filesystem and has a healthcheck
that fails when the polling loop stops updating the heartbeat.

## Deploying to greytiger

```console
./deploy.sh
```

The script syncs the project to `/home/demg/instagram-to-telegram`, builds the
image and restarts the service. `.env` and the state volume stay on the server;
create `.env` there once from `.env.example`.

## Graph API limitations

- Only public media is returned.
- `recent_media` returns posts from the last **24 hours** only, so the poll
  interval must stay well below 24 hours.
- At most 50 items per request.
- **30 unique hashtags per rolling 7 days.** Repeated queries of the same hashtag
  do not count against the limit, which is why polling one hashtag frequently is
  fine. The hashtag id is cached in SQLite.
- The response does not include `username`, so posts have no “by @user” prefix.
- `media_url` is missing for some reels (disabled downloads, copyrighted audio).
- Token refresh requires the token to be at least 24 hours old; the sender refreshes
  every 7 days.

## Tests

```console
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
```
