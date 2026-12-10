#!/bin/sh
# Starts the pyezvizapi stream proxy. One HTTP client = one cloud stream = the doorbell wakes up.
# The proxy has no auth: it listens only inside the compose network; go2rtc publishes the web player with a password.
set -eu

if [ ! -s ezviz_token.json ]; then
    echo "No /data/ezviz_token.json. Log in once first (.ai/modules/ezviz-proxy/kod/README.md, '3. Właściciel: logowanie i kod')." >&2
    exit 1
fi

set -- pyezvizapi --token-file ezviz_token.json --save-token \
    stream proxy \
    --serial "${EZVIZ_SERIAL:?}" \
    --channel "${EZVIZ_CHANNEL:-1}" \
    --listen-host 0.0.0.0 \
    --listen-port 8558

# Only when "Image encryption" is on in the EZVIZ app. The DP2C stream was clear on 2026-11-09,
# and --decrypt-video on a clear stream corrupts HEVC. Media key = verification code from the sticker;
# without it pyezvizapi asks the cloud, which needs an MFA code.
if [ "${EZVIZ_DECRYPT:-0}" = "1" ]; then
    set -- "$@" --decrypt-video
    if [ -n "${EZVIZ_MEDIA_KEY:-}" ]; then
        set -- "$@" --media-key "$EZVIZ_MEDIA_KEY"
    fi
fi

exec "$@"
