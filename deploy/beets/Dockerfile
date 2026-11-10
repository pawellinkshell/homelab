# beets (HOM-104, HOM-115, HOM-116): obraz linuxserver + czcionka do okładek składanek, bsdtar do archiwów,
# aubio (BPM) i keyfinder-cli (tonacja).
# bsdtar (libarchive) czyta RAR4/RAR5, ZIP i 7z; alpine'owy 7zip nie ma kodeka RAR.
# Obraz bazowy aktualizuje Renovate; pakiety Alpine odświeżają się przy każdym przebudowaniu.
FROM lscr.io/linuxserver/beets:2.14.1-ls359@sha256:01e4d6177968a8312843f0b1b19d766ee2f07eb08b327ef2ae9422a5dcd2364a

RUN apk add --no-cache font-dejavu libarchive-tools aubio keyfinder-cli
