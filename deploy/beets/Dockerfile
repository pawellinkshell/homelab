# beets (HOM-104, HOM-115, HOM-116): obraz linuxserver + czcionka do okładek składanek, bsdtar do archiwów,
# aubio (BPM) i keyfinder-cli (tonacja).
# bsdtar (libarchive) czyta RAR4/RAR5, ZIP i 7z; alpine'owy 7zip nie ma kodeka RAR.
# Obraz bazowy aktualizuje Renovate; pakiety Alpine odświeżają się przy każdym przebudowaniu.
FROM lscr.io/linuxserver/beets:2.14.1-ls363@sha256:eda7a1a41db7249c777c0972f783abf6446a42e26f2916a413cf4ae8baf9dabf

# coreutils: GNU `mv -nT` w inbox-loop.sh (HOM-1052), niezależnie od tego, co ma obraz bazowy.
RUN apk add --no-cache font-dejavu libarchive-tools aubio keyfinder-cli coreutils
