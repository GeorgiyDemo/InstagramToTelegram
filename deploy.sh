#!/usr/bin/env bash
# Sync the sender to greytiger and restart the container.
# The .env file and the SQLite state volume live on the server only.
set -euo pipefail

HOST="${HOST:-greytiger}"
REMOTE="${REMOTE:-/home/demg/instagram-to-telegram}"

cd "$(dirname "$0")"

echo "==> checking $HOST:$REMOTE/.env"
ssh "$HOST" "test -f '$REMOTE/.env'" || {
  echo "no .env on $HOST:$REMOTE — create it from .env.example first" >&2
  exit 1
}

echo "==> syncing to $HOST:$REMOTE"
ssh "$HOST" "mkdir -p '$REMOTE'"
rsync -az --delete \
  --exclude '.git' --exclude '.venv' --exclude '__pycache__' \
  --exclude '.pytest_cache' --exclude '.DS_Store' --exclude '.env' \
  --exclude 'data' \
  ./ "$HOST:$REMOTE/"

echo "==> building"
ssh "$HOST" "cd '$REMOTE' && docker compose build"

echo "==> starting"
ssh "$HOST" "cd '$REMOTE' && docker compose up -d && docker compose ps"

echo "==> recent logs"
ssh "$HOST" "cd '$REMOTE' && docker compose logs --tail=30"
