# syntax=docker/dockerfile:1@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
# Analiza dźwięku Essentia (HOM-117): nastrój, taneczność, wokal, style Discogs.
# Rozpoznawanie utworów po dźwięku (HOM-127): shazamio, nieoficjalny klient Shazam (shazam.py).
# Osobny obraz, bo essentia-tensorflow ma tylko koła manylinux (glibc), a obraz beets to Alpine.
# Obraz bazowy i pip aktualizuje Renovate; pakiety Debiana (ffmpeg) odświeża każde przebudowanie.
# Modele (CC BY-NC-ND 4.0, użytek prywatny) są pobierane przy budowaniu i sprawdzane sumą SHA-256.
# Python 3.14: essentia-tensorflow 2.1b6.dev1438 ma koło tylko dla 3.14 (Renovate: allowedVersions 3.14.x, HOM-492).
FROM python:3.14-slim-trixie@sha256:9aaa474097d094040649f2162a627c0049b408f52138d980916788d80f04802f

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

ARG M=https://essentia.upf.edu/models
ADD --checksum=sha256:3ed9af50d5367c0b9c795b294b00e7599e4943244f4cbd376869f3bfc87721b1 $M/feature-extractors/discogs-effnet/discogs-effnet-bs64-1.pb /models/
ADD --checksum=sha256:3885ba078a35249af94b8e5e4247689afac40deca4401a4bc888daf5a579c01c $M/classification-heads/genre_discogs400/genre_discogs400-discogs-effnet-1.pb /models/
ADD --checksum=sha256:2d367319d9b782ffa10f69abf0e805b3ac4e10899025e5bdbaceda3919b243e0 $M/classification-heads/genre_discogs400/genre_discogs400-discogs-effnet-1.json /models/
ADD --checksum=sha256:bbd773a27002978179dd6fc5ffb75b7c41e6a7e412b5c5254d51a025e5b9373e $M/classification-heads/mood_party/mood_party-discogs-effnet-1.pb /models/
ADD --checksum=sha256:de322aee7f4da29ecbd149c86e7964bd6fabe41ca85698a0be40a39d49e88633 $M/classification-heads/mood_happy/mood_happy-discogs-effnet-1.pb /models/
ADD --checksum=sha256:4865cba49968b6ec295db3e8af6b4a7bb506b1a646628b9f07ee9910d52df82c $M/classification-heads/mood_sad/mood_sad-discogs-effnet-1.pb /models/
ADD --checksum=sha256:2c5aa6666b58fe80429a2dc677a135e9995922889b5a399af87d1c15f0ebb71d $M/classification-heads/mood_relaxed/mood_relaxed-discogs-effnet-1.pb /models/
ADD --checksum=sha256:7705284e3a67f23f04d3f2fd75e18a82c0e70db8875b7b6f7061f2432de80858 $M/classification-heads/mood_aggressive/mood_aggressive-discogs-effnet-1.pb /models/
ADD --checksum=sha256:e1251f02cdc846445e2bc1fb3fe9963e32728c5c000e009188ae47c8963cb4c4 $M/classification-heads/danceability/danceability-discogs-effnet-1.pb /models/
ADD --checksum=sha256:c8033548e17c292874265db62e82a051247768d10375a35a769e7bf695f16acf $M/classification-heads/voice_instrumental/voice_instrumental-discogs-effnet-1.pb /models/
RUN chmod -R a+rX /models

COPY requirements-shazam.txt /tmp/requirements-shazam.txt
RUN pip install --no-cache-dir -r /tmp/requirements-shazam.txt
COPY analyze.py shazam.py /app/
USER 1000:1000
EXPOSE 8000
HEALTHCHECK --interval=60s --timeout=5s CMD ["python3", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]
CMD ["python3", "-u", "/app/analyze.py"]
