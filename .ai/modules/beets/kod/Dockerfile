# beets (HOM-104, HOM-115, HOM-116): obraz linuxserver + czcionka do okładek składanek, bsdtar do archiwów,
# aubio (BPM) i keyfinder-cli (tonacja).
# bsdtar (libarchive) czyta RAR4/RAR5, ZIP i 7z; alpine'owy 7zip nie ma kodeka RAR.
# Obraz bazowy aktualizuje Renovate; pakiety Alpine odświeżają się przy każdym przebudowaniu.
FROM lscr.io/linuxserver/beets:2.15.0-ls366@sha256:83cc57e302570cfb5d4ec88172e9b1d92f8b4972ef22ed2ef3b1ba540e710363

# coreutils: GNU `mv -nT` w inbox-loop.sh (HOM-1052), niezależnie od tego, co ma obraz bazowy.
RUN apk add --no-cache font-dejavu libarchive-tools aubio keyfinder-cli coreutils
