# beets (HOM-104, HOM-115, HOM-116): obraz linuxserver + czcionka do okładek składanek, bsdtar do archiwów,
# aubio (BPM) i keyfinder-cli (tonacja).
# bsdtar (libarchive) czyta RAR4/RAR5, ZIP i 7z; alpine'owy 7zip nie ma kodeka RAR.
# Obraz bazowy aktualizuje Renovate; pakiety Alpine odświeżają się przy każdym przebudowaniu.
FROM lscr.io/linuxserver/beets:2.14.1-ls360@sha256:ee3cd57afcd06077338a4fed68b4d050e31ec18cd6552d708a36e81932258a83

RUN apk add --no-cache font-dejavu libarchive-tools aubio keyfinder-cli
