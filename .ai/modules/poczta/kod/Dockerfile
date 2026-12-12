# Mail archive (HOM-123): mbsync pulls four private mailboxes into Maildir, read-only.
# Debian, not Alpine: the XOAUTH2 SASL plugin for Outlook/Hotmail (libsasl2-modules-kdexoauth2)
# is in Debian trixie; Alpine has it only in edge/testing.
# Base image is updated by Renovate; isync, SASL modules and Node.js come from Debian at build time.
# Claude Code (HOM-224): odsiew's weekly rule review runs `claude -p` on the owner's Claude
# subscription; its version is updated by Renovate (custom regex on the ARG below).
# app-deploy rebuilds the image when this file changes (manifest "build", HOM-1349).
FROM python:3.13.18-slim-trixie@sha256:e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90

# renovate: datasource=npm depName=@anthropic-ai/claude-code
ARG CLAUDE_CODE_VERSION=2.1.340

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      isync libsasl2-modules libsasl2-modules-kdexoauth2 ca-certificates nodejs npm \
 && npm install -g --omit=dev "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
 && npm cache clean --force \
 && apt-get purge -y npm && apt-get autoremove -y \
 && rm -rf /var/lib/apt/lists/* \
 && mbsync -v && claude --version

USER 1000:1000
ENTRYPOINT ["python", "-u", "/app/poczta.py"]
CMD ["loop"]
