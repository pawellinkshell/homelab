# EZVIZ cloud (VTM) -> local HTTP MPEG-TS proxy (HOM-114).
# Base image and requirements.txt are updated by Renovate; ffmpeg comes from Debian at build time.
# app-deploy rebuilds the image when this file, entrypoint.sh or requirements.txt change (manifest.json).
FROM python:3.13.18-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --root-user-action=ignore -r /tmp/requirements.txt

COPY entrypoint.sh /usr/local/bin/ezviz-proxy
RUN chmod 0755 /usr/local/bin/ezviz-proxy

# Token file lives here (bind mount /opt/ezviz-proxy/data, owned by 1000).
WORKDIR /data
USER 1000:1000
ENTRYPOINT ["/usr/local/bin/ezviz-proxy"]
