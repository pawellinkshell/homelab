# beets (HOM-104, HOM-115, HOM-116): obraz linuxserver + czcionka do okładek składanek, bsdtar do archiwów,
# aubio (BPM) i keyfinder-cli (tonacja).
# bsdtar (libarchive) czyta RAR4/RAR5, ZIP i 7z; alpine'owy 7zip nie ma kodeka RAR.
# Obraz bazowy aktualizuje Renovate; pakiety Alpine odświeżają się przy każdym przebudowaniu.
FROM lscr.io/linuxserver/beets:2.15.0-ls364@sha256:2744bef471b92c01f9868dc7c3b9838933cccf137388ef82935f63c29e9b4f47

# coreutils: GNU `mv -nT` w inbox-loop.sh (HOM-1052), niezależnie od tego, co ma obraz bazowy.
RUN apk add --no-cache font-dejavu libarchive-tools aubio keyfinder-cli coreutils
