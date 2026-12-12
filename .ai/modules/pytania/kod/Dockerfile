# Claude for free questions to the voice assistant (HOM-315): serwer.py (stdlib Python, mounted
# from /opt/pytania) pretends to be Ollama for Home Assistant and runs `claude -p` on the owner's
# Claude subscription (no pay-as-you-go API key). This image adds only Claude Code and tzdata.
# Base image: Renovate (dockerfile). Claude Code: Renovate (custom regex on the ARG below).
# Deploy a change: ssh pve-op app-deploy pytania (it builds this image, "build" in manifest.json).
FROM python:3.13.18-alpine3.24@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e

# renovate: datasource=npm depName=@anthropic-ai/claude-code
ARG CLAUDE_CODE_VERSION=2.1.340

RUN apk add --no-cache nodejs npm tzdata \
 && npm install -g --omit=dev "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
 && npm cache clean --force \
 && claude --version

USER 1000:1000
ENTRYPOINT ["python", "-u", "/app/serwer.py"]
