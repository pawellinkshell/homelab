# Deadlines and the Claude step (HOM-163, HOM-166, HOM-215). terminy.py and uzupelnij.py are
# stdlib Python mounted from /opt/paperless/terminy; this image adds Claude Code, so the Claude
# step runs `claude -p` on the owner's Claude subscription (no pay-as-you-go API key), and
# poppler-utils (pdftoppm) turns PDF pages into images for the OCR step (HOM-167, ocr_ai.py).
# Base image: Renovate (dockerfile). Claude Code: Renovate (custom regex on the ARG below).
# Node.js comes from Alpine at build time. Rebuild after a change: docker compose build terminy.
FROM python:3.13.18-alpine3.24@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e

# renovate: datasource=npm depName=@anthropic-ai/claude-code
ARG CLAUDE_CODE_VERSION=2.1.340

RUN apk add --no-cache nodejs npm poppler-utils \
 && npm install -g --omit=dev "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
 && npm cache clean --force \
 && claude --version \
 && pdftoppm -v

USER 1000:1000
ENTRYPOINT ["python", "-u", "/app/terminy.py"]
CMD ["loop"]
