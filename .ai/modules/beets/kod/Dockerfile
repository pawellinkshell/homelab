# beets (HOM-104, HOM-115, HOM-116): obraz linuxserver + czcionka do okładek składanek, bsdtar do archiwów,
# aubio (BPM) i keyfinder-cli (tonacja).
# bsdtar (libarchive) czyta RAR4/RAR5, ZIP i 7z; alpine'owy 7zip nie ma kodeka RAR.
# Obraz bazowy aktualizuje Renovate; pakiety Alpine odświeżają się przy każdym przebudowaniu.
FROM lscr.io/linuxserver/beets:2.15.0-ls365@sha256:76f171fd0fc6cef7f3893ce61048e2ea5dcd6e01170c4ade3f79a7298db6fcef

# coreutils: GNU `mv -nT` w inbox-loop.sh (HOM-1052), niezależnie od tego, co ma obraz bazowy.
RUN apk add --no-cache font-dejavu libarchive-tools aubio keyfinder-cli coreutils
