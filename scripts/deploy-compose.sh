#!/usr/bin/env bash
set -euo pipefail

: "${DEPLOY_ENV:?Set DEPLOY_ENV to staging or production}"
: "${APP_IMAGE:?Set APP_IMAGE to an immutable image digest}"
: "${APP_VERSION:?Set APP_VERSION}"
: "${GIT_COMMIT:?Set GIT_COMMIT}"
: "${SECRET_KEY:?Set SECRET_KEY}"
: "${ADMIN_USERNAME:?Set ADMIN_USERNAME}"
: "${ADMIN_PASSWORD:?Set ADMIN_PASSWORD}"
[[ "$DEPLOY_ENV" == staging || "$DEPLOY_ENV" == production ]] || { echo "Unknown deployment environment." >&2; exit 2; }
[[ "$APP_IMAGE" =~ @sha256:[a-fA-F0-9]{64}$ ]] || { echo "APP_IMAGE must be pinned to a sha256 digest." >&2; exit 2; }
[[ ${#SECRET_KEY} -ge 32 ]] || { echo "SECRET_KEY must contain at least 32 characters." >&2; exit 2; }
[[ ${#ADMIN_PASSWORD} -ge 12 ]] || { echo "ADMIN_PASSWORD must contain at least 12 characters." >&2; exit 2; }

export PORT="${PORT:-5000}"
PROJECT="perpustakaan-kampus-${DEPLOY_ENV}"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/perpustakaan-kampus"
CURRENT_FILE="$STATE_DIR/${DEPLOY_ENV}.current"
PREVIOUS_FILE="$STATE_DIR/${DEPLOY_ENV}.previous"
mkdir -p "$STATE_DIR"

compose() { docker compose -p "$PROJECT" "$@"; }
smoke() {
  local base="http://127.0.0.1:${PORT}"
  for _ in {1..15}; do
    if curl --fail --silent "$base/health" >/dev/null &&
       curl --fail --silent "$base/ready" >/dev/null &&
       curl --fail --silent "$base/version" | grep -Fq "\"version\":\"${APP_VERSION}\""; then return 0; fi
    sleep 2
  done
  return 1
}
smoke_ready() {
  local base="http://127.0.0.1:${PORT}"
  for _ in {1..15}; do
    if curl --fail --silent "$base/health" >/dev/null &&
       curl --fail --silent "$base/ready" >/dev/null &&
       curl --fail --silent "$base/version" >/dev/null; then return 0; fi
    sleep 2
  done
  return 1
}
rollback_previous() {
  if [[ -s "$CURRENT_FILE" ]]; then
    local old_image
    old_image="$(cat "$CURRENT_FILE")"
    echo "Smoke check failed; restoring previous image." >&2
    export APP_IMAGE="$old_image"
    compose pull web && compose up --no-build --pull always -d web || return 1
    smoke_ready || return 1
  else
    echo "Smoke check failed and no previous image is recorded." >&2
    return 1
  fi
}

compose config --quiet
compose pull web
compose up --no-build --pull always -d web
if ! smoke; then
  rollback_previous
  exit 1
fi
if ! compose exec -T web python /app/scripts/smoke_transactions.py; then
  echo "Transaction smoke test failed." >&2
  rollback_previous
  exit 1
fi
if [[ -s "$CURRENT_FILE" ]]; then cat "$CURRENT_FILE" > "$PREVIOUS_FILE"; fi
printf '%s\n' "$APP_IMAGE" > "$CURRENT_FILE"
echo "${DEPLOY_ENV} deployment passed health, readiness, and version smoke checks."
