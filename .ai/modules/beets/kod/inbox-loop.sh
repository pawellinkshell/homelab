#!/bin/sh
# beets (HOM-104, HOM-115, HOM-116, HOM-117, HOM-118, HOM-127, HOM-189, HOM-184): co godzinę porządkuje nową muzykę z /inbox i przenosi ją do /music.
#   /inbox/albumy/<folder albumu>/  -> import albumu (dopasowanie MusicBrainz)
#   /inbox/single/...               -> import pojedynczych utworów (także w podfolderach)
#   nagrania ze Spotify (Resona, HOM-189) gdziekolwiek w /inbox -> /inbox/nagrania/<wykonawca>/<album>/
#                                      -> import albumu z tagami nagrania, bez dopasowania (recordings.py)
#   inna muzyka poza albumy/ i single/ -> single/
# Najpierw preclean.py czyści tagi (śmieci z serwisów mp3, %20, krzaki, artysta z nazwy pliku).
# Bez pewnego dopasowania plik trafia do biblioteki z oczyszczonymi tagami (quiet_fallback: asis).
# Pliki inne niż muzyka zostają w /inbox. Log: /config/import.log i docker logs beets.
set -uf  # -f: wzorce *.mp3 w $AUDIO trafiają do find, nie do powłoki
AUDIO='-iname *.mp3 -o -iname *.flac -o -iname *.m4a -o -iname *.ogg -o -iname *.wma -o -iname *.opus'
has_audio() { [ -n "$(find "$1" -type f \( $AUDIO \) -print -quit 2>/dev/null)" ]; }
ARCHIVES='-iname *.rar -o -iname *.zip -o -iname *.7z'
# /inbox/spotify: eksport danych ze Spotify (ZIP z JSON, HOM-184) dla `beet spotify`, nie album do rozpakowania.
has_archive() { [ -n "$(find /inbox -path /inbox/spotify -prune -o -type f \( $ARCHIVES \) -print -quit 2>/dev/null)" ]; }
# Archiwa (HOM-115, bsdtar z Dockerfile): paczki dzwonków do /dzwonki, reszta jako album do
# /inbox/albumy/<nazwa archiwum>/. Rozpakowane archiwum trafia do /odlozone/archiwa (nic nie ginie).
# Uszkodzone lub niepełne archiwum (część wieloczęściowego RAR) idzie w całości do
# /odlozone/archiwa-uszkodzone, a to, co z niego wyszło, jest usuwane: urwane mp3 nie trafią do biblioteki.
# Nic istniejącego nie jest nadpisywane (HOM-1042): zajęta nazwa dostaje -1, -2… (/odlozone nie ma kopii).
wolna() { c="$1${2:-}" n=0; while [ -e "$c" ]; do n=$((n+1)); c="$1-$n${2:-}"; done; printf %s "$c"; }
unpack() {
  find /inbox -path /inbox/spotify -prune -o -type f \( $ARCHIVES \) -print | while IFS= read -r a; do
    name=$(basename "$a"); ext=".${name##*.}"; name=${name%.*}
    case "$(printf %s "$name" | tr 'A-Z' 'a-z')" in
      *dzwonk*) dest=$(wolna "/dzwonki/$name") ;;
      *) dest=$(wolna "/inbox/albumy/$name") ;;
    esac
    # Własny, ukryty katalog roboczy (HOM-1050): nie kasuje cudzego folderu, a /inbox/albumy/*/ go pomija.
    # shortcut: resztka po przerwanym rozpakowaniu zostaje w ${dest%/*}/.rozpakowywanie*, sprzątać ręcznie.
    tmp=$(wolna "${dest%/*}/.rozpakowywanie")
    { mkdir -p "${dest%/*}" && mkdir "$tmp"; } || continue
    if bsdtar -xf "$a" -C "$tmp" 2>/dev/null; then
      find "$tmp" -type l -delete  # bez dowiązań z archiwum
      dest=$(wolna "$dest")  # nazwa mogła się zająć w czasie rozpakowywania
      mv -nT "$tmp" "$dest"  # -T: gdy $dest jednak powstał, nie wkłada do niego (HOM-1052)
      [ -e "$tmp" ] && { echo "ERR archiwum: $dest zajęte, rozpakowane zostaje w $tmp"; continue; }
      mkdir -p /odlozone/archiwa && mv -n "$a" "$(wolna "/odlozone/archiwa/$name" "$ext")"
      echo "$(date -Is) archiwum: $a -> $dest"
    else
      rm -rf "$tmp"
      mkdir -p /odlozone/archiwa-uszkodzone && mv -n "$a" "$(wolna "/odlozone/archiwa-uszkodzone/$name" "$ext")"
      echo "ERR archiwum uszkodzone, odłożone: $a"
    fi
  done
}
# Cisza nocna (HOM-542): bez importu i analizy (essentia, do 2 GB) w oknie kopii nocnej 01:30–05:00
# czasu lokalnego (/etc/localtime z CT 101). Pliki czekają w /inbox do następnego obiegu.
CISZA_OD=${BEETS_CISZA_OD:-0130}
CISZA_DO=${BEETS_CISZA_DO:-0500}
cisza() { t=$(date +%H%M); [ "$t" -ge "$CISZA_OD" ] && [ "$t" -lt "$CISZA_DO" ]; }
mkdir -p /inbox/albumy /inbox/single
while :; do
  if cisza; then
    sleep 600
    continue
  fi
  if has_audio /inbox || has_archive; then
    # Upload w toku (FileBrowser): czekaj, aż przez 2 minuty nic się nie zmieni.
    while [ -n "$(find /inbox -type f -mmin -2 -print -quit 2>/dev/null)" ]; do sleep 60; done
    echo "$(date -Is) preclean"
    python3 /preclean.py --apply /inbox | grep -E '^(ERR|ARCHIVE|files=)'
    unpack  # po preclean: ten zmienia nazwy archiwów udających mp3 („X.rar.mp3”) na .rar
    # Nagrania ze Spotify (HOM-189): tekst z .lrc, wytwórnia, okładka; tagi ze Spotify zostają (-A).
    # Potem kolejne utwory tego samego albumu łączą się w jeden album, tytuły „X - Remix” -> „X (Remix)”,
    # gorsza kopia (np. mp3) idzie do /odlozone, a playlisty wskazują nagranie.
    beet recordings --apply stage </dev/null 2>&1 >/dev/null | grep -vE '^# '
    set +f
    for d in /inbox/nagrania/*/*/; do
      has_audio "$d" || continue
      echo "$(date -Is) import nagrania: $d"
      beet import -A --set data_source=Spotify "$d" </dev/null
    done
    beet recordings --apply clean merge tidy </dev/null 2>&1 >/dev/null | grep -vE '^# '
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
    find /inbox/albumy /inbox/single /inbox/nagrania -mindepth 1 -type d -empty -delete 2>/dev/null
    # Cała biblioteka: jedna pisownia wykonawcy, tag ARTISTS dla duetów, okładki singli z Deezer.
    echo "$(date -Is) libnorm"
    beet libnorm --apply case artists covers </dev/null | tail -3
    # Dzwonki i gorsze kopie na bok, AcoustID, rok i gatunki (HOM-115).
    echo "$(date -Is) enrich"
    beet enrich --apply aside acoustid </dev/null 2>&1 >/dev/null | grep -vE '^# '
    # Utwory bez wykonawcy: wyszukiwanie tytułu w katalogach i Shazam (HOM-127). Przed meta: ta chce wykonawcy.
    echo "$(date -Is) identify"
    beet identify --apply </dev/null 2>&1 >/dev/null | grep -vE '^# '
    beet enrich --apply meta years </dev/null 2>&1 >/dev/null | grep -vE '^# '
    # Śmieci w tagach, gatunek i rok z iTunes, teksty z LRCLIB, okładki, BPM, tonacja (HOM-116),
    # ReplayGain (wtyczka replaygain, pomija policzone). Przed składankami: gatunek wybiera składankę.
    echo "$(date -Is) extras"
    beet extras --apply </dev/null 2>&1 >/dev/null | grep -vE '^# '
    beet replaygain </dev/null 2>&1 | grep -iE 'error|warn' | tail -5
    # Rok, styl, wytwórnia i okładka z Discogs (HOM-118): tylko przy zgodnym wykonawcy i tytule.
    # Przed analysis: styl z Discogs wygrywa ze stylem zgadniętym z dźwięku.
    echo "$(date -Is) discogs"
    beet discogsfill --apply </dev/null 2>&1 >/dev/null | grep -vE '^# '
    # Nastrój, style i jakość z analizy dźwięku (HOM-117, kontener essentia); uzupełnia gatunek przed składankami.
    echo "$(date -Is) analysis"
    beet analysis --apply essentia </dev/null 2>&1 >/dev/null | grep -vE '^# '
    # Składanki i playlisty (HOM-115, HOM-117).
    beet enrich --apply comps playlists </dev/null 2>&1 >/dev/null | grep -vE '^# '
    beet analysis --apply playlists </dev/null >/dev/null
    echo "$(date -Is) gotowe"
  fi
  # Playlisty ze Spotify i lista brakujących (HOM-184): co godzinę, także bez nowej muzyki (nowy eksport).
  # Pliki zmieniają się tylko, gdy zmienia się treść.
  if [ -d /inbox/spotify ]; then
    beet spotify --apply </dev/null 2>&1 | grep -E '^(zapis|# utwory)|rror'
  fi
  sleep "${BEETS_INTERVAL:-3600}"
done
