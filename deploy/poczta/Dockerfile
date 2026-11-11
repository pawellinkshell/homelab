# Mail archive (HOM-123): mbsync pulls four private mailboxes into Maildir, read-only.
# Debian, not Alpine: the XOAUTH2 SASL plugin for Outlook/Hotmail (libsasl2-modules-kdexoauth2)
# is in Debian trixie; Alpine has it only in edge/testing.
# Base image is updated by Renovate; isync and SASL modules come from Debian at build time.
FROM python:3.13.18-slim-trixie@sha256:e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      isync libsasl2-modules libsasl2-modules-kdexoauth2 ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && mbsync -v

USER 1000:1000
ENTRYPOINT ["python", "-u", "/app/poczta.py"]
CMD ["loop"]
