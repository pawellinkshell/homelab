#!/bin/sh
# beets (HOM-104): co godzinę porządkuje nową muzykę z /inbox i przenosi ją do /music.
#   /inbox/albumy/<folder albumu>/  -> import albumu (dopasowanie MusicBrainz)
#   /inbox/single/...               -> import pojedynczych utworów (także w podfolderach)
# Najpierw preclean.py czyści tagi (śmieci z serwisów mp3, %20, krzaki, artysta z nazwy pliku).
# Bez pewnego dopasowania plik trafia do biblioteki z oczyszczonymi tagami (quiet_fallback: asis).
# Pliki inne niż muzyka zostają w /inbox. Log: /config/import.log i docker logs beets.
set -uf  # -f: wzorce *.mp3 w $AUDIO trafiają do find, nie do powłoki
AUDIO='-iname *.mp3 -o -iname *.flac -o -iname *.m4a -o -iname *.ogg -o -iname *.wma -o -iname *.opus'
has_audio() { [ -n "$(find "$1" -type f \( $AUDIO \) -print -quit 2>/dev/null)" ]; }
mkdir -p /inbox/albumy /inbox/single
while :; do
  if has_audio /inbox; then
    # Upload w toku (FileBrowser): czekaj, aż przez 2 minuty nic się nie zmieni.
    while [ -n "$(find /inbox -type f -mmin -2 -print -quit 2>/dev/null)" ]; do sleep 60; done
    echo "$(date -Is) preclean"
    python3 /preclean.py --apply /inbox | grep -E '^(ERR|ARCHIVE|files=)'
    set +f
    for d in /inbox/albumy/*/; do
      has_audio "$d" || continue
      echo "$(date -Is) import albumu: $d"
      beet import "$d" </dev/null
    done
    set -f
    # Single folder po folderze, od najgłębszych: jeden długi proces beets wyczerpywał
    # limit otwartych plików po ~500 utworach („unable to open database file”).
    find /inbox/single -depth -type d | while IFS= read -r d; do
      has_audio "$d" || continue
      echo "$(date -Is) import singli: $d"
      beet import -s "$d" </dev/null
    done
    find /inbox/albumy /inbox/single -mindepth 1 -type d -empty -delete
    # Cała biblioteka: jedna pisownia wykonawcy, tag ARTISTS dla duetów, okładki singli z Deezer.
    echo "$(date -Is) libnorm"
    beet libnorm --apply case artists covers </dev/null | tail -3
    echo "$(date -Is) gotowe"
  fi
  sleep "${BEETS_INTERVAL:-3600}"
done
