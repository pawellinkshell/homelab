# Health collector (HOM-278): zbieracz/*.py (stdlib) + garminconnect for the Garmin pull.
# Base image and requirements.txt: Renovate (owner merges; Python only 3.13.x).
# After a change `ssh pve-op app-deploy zdrowie` rebuilds it ("build" in manifest.json, HOM-417).
FROM python:3.13.18-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt

COPY zbieracz/archiwum.py zbieracz/wykresy.py zbieracz/zbieracz.py /app/
WORKDIR /app
USER 1000:1000
ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "/app/zbieracz.py"]
CMD ["petla"]
