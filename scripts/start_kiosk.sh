#!/usr/bin/env bash
# Launch Chromium in kiosk mode against the local pooplesOS UI.
set -euo pipefail

URL="${POOPLES_URL:-http://127.0.0.1:8080}"
BROWSER=""
for candidate in chromium-browser chromium google-chrome; do
  if command -v "${candidate}" >/dev/null 2>&1; then
    BROWSER="${candidate}"
    break
  fi
done

if [[ -z "${BROWSER}" ]]; then
  echo "Chromium is not installed." >&2
  exit 1
fi

# Wait for the backend to answer before opening the dash UI.
for _ in $(seq 1 40); do
  if curl -fsS "${URL}/api/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

exec "${BROWSER}" \
  --kiosk \
  --noerrdialogs \
  --disable-infobars \
  --disable-session-crashed-bubble \
  --check-for-update-interval=31536000 \
  --autoplay-policy=no-user-gesture-required \
  --start-fullscreen \
  "${URL}"
