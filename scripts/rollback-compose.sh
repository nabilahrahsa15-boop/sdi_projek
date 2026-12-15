#!/usr/bin/env bash
set -euo pipefail

: "${DEPLOY_ENV:?Set DEPLOY_ENV to staging or production}"
: "${APP_VERSION:?Set expected APP_VERSION}"
: "${SECRET_KEY:?Set SECRET_KEY}"
: "${ADMIN_USERNAME:?Set ADMIN_USERNAME}"
: "${ADMIN_PASSWORD:?Set ADMIN_PASSWORD}"
[[ "$DEPLOY_ENV" == staging || "$DEPLOY_ENV" == production ]] || { echo "Unknown deployment environment." >&2; exit 2; }
export PORT="${PORT:-5000}"
PROJECT="perpustakaan-kampus-${DEPLOY_ENV}"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/perpustakaan-kampus"
CURRENT_FILE="$STATE_DIR/${DEPLOY_ENV}.current"
PREVIOUS_FILE="$STATE_DIR/${DEPLOY_ENV}.previous"
[[ -s "$PREVIOUS_FILE" ]] || { echo "No previous successful image is recorded." >&2; exit 1; }
CURRENT_IMAGE="$(cat "$CURRENT_FILE")"
export APP_IMAGE="$(cat "$PREVIOUS_FILE")"
compose() { docker compose -p "$PROJECT" "$@"; }
compose pull web
compose up --no-build --pull always -d web
BASE="http://127.0.0.1:${PORT}"
curl --fail --silent --show-error "$BASE/health" >/dev/null
curl --fail --silent --show-error "$BASE/ready" >/dev/null
curl --fail --silent --show-error "$BASE/version" | grep -Fq "\"version\":\"${APP_VERSION}\""
printf '%s\n' "$APP_IMAGE" > "$CURRENT_FILE"
printf '%s\n' "$CURRENT_IMAGE" > "$PREVIOUS_FILE"
echo "${DEPLOY_ENV} rolled back and passed smoke checks."
