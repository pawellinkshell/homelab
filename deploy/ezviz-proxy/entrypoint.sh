#!/bin/sh
# Starts the pyezvizapi stream proxy. One HTTP client = one cloud stream = the doorbell wakes up.
# The proxy has no auth: it listens only inside the compose network; go2rtc publishes RTSP with a password.
set -eu

if [ ! -s ezviz_token.json ]; then
    echo "No /data/ezviz_token.json. Log in once first (deploy/ezviz-proxy/README.md, 'Logowanie')." >&2
    exit 1
fi

set -- pyezvizapi --token-file ezviz_token.json --save-token \
    stream proxy \
    --serial "${EZVIZ_SERIAL:?}" \
    --channel "${EZVIZ_CHANNEL:-1}" \
    --listen-host 0.0.0.0 \
    --listen-port 8558 \
    --decrypt-video

# Verification code from the doorbell sticker = media decrypt key. Without it pyezvizapi asks the cloud.
if [ -n "${EZVIZ_MEDIA_KEY:-}" ]; then
    set -- "$@" --media-key "$EZVIZ_MEDIA_KEY"
fi

exec "$@"
