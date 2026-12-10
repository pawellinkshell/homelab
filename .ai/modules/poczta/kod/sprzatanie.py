#!/usr/bin/env python3
"""Source mailbox cleanup (HOM-173): move approved noise to the provider's Trash over IMAP.

The archive fetch (poczta.py + mbsync) stays read-only. This separate tool is the only code
that writes to a source mailbox, and it only ever MOVES a message to that mailbox's Trash: it
never deletes permanently and never touches the local archive. It runs by hand as the compose
service `sprzatanie` (profile `reczne`, never started by `up -d`):

  plan                      scan the archive, write /wyniki/plan.json, print counts per list,
                            account and sender domain (no addresses, no subjects)
  przenies KONTO [--domena D] [--limit N] [--tak]
                            move planned messages of one account to its Trash; without --tak
                            only a dry run (connects, matches, moves nothing). Every move is
                            appended to /wyniki/dziennik.jsonl
  sprawdz KONTO             for every logged move: the archive file still exists, the message
                            is in the source Trash and no longer in its source folder

Lists approved by the owner (HOM-173, 2026-11-15), only the sender domains named in the
approved list (ZATWIERDZONE_A/B; an exact domain, not its subdomains):
  A  noise: the rule tree (.ai/modules/poczta/kod/drzewo-regul.txt) still labels the message "szum"
  B  dead sources: the domain is not in the tree at all, the message is bulk
     (List-Unsubscribe/List-Id/Precedence) and was never read
A domain joins only through a new owner approval in Linear and a change of these lists.
Always kept: subjects about an account (password, login, registration, activation, address
confirmation, code, security), mail from the owner's own addresses, anything in Trash, Spam,
Sent or Drafts, and messages without a Message-ID (a move could not be verified).

How a message is found on the server: the Maildir file name carries mbsync's local UID, the
folder's .mbsyncstate maps it to the server UID, the server's UIDVALIDITY must equal the one
mbsync stored, and the Message-ID fetched from the server must equal the archive's. Anything
that does not match is skipped and counted, never guessed.

Secrets: the same files as poczta.py (/sekrety); values are never printed or logged.
"""
import argparse
import collections
import datetime
import email
import email.policy
import email.utils
import imaplib
import json
import os
import re
import ssl
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
sys.path.insert(0, HERE)

POCZTA = os.environ.get("POCZTA_DANE", "/poczta")
WYNIKI = os.environ.get("SPRZATANIE_WYNIKI", "/wyniki")
PLAN = os.path.join(WYNIKI, "plan.json")
DZIENNIK = os.path.join(WYNIKI, "dziennik.jsonl")
MAX_PLIK = 256 * 1024
PACZKA = 50              # UIDs per FETCH/MOVE command
# Owner approved the lists on 2026-11-15; later mail is not part of that approval.
DO_DNIA = os.environ.get("SPRZATANIE_DO", "2026-11-15")

# Named in the list the owner approved (HOM-173 comment 2026-11-13, approval 2026-11-15).
ZATWIERDZONE_A = frozenset((
    "infopigula.pl", "eu.temuemail.com", "m1.email.samsung.com", "info.glovoapp.com",
    "alertbilecik.pl", "news.caffenero.com", "mail.adobe.com", "update.strava.com",
    "vangraaf.com", "timcatering.pl", "eu-shop.temuemail.com", "insideapple.apple.com",
    "emea.garmin.com", "risescience.com", "selections.aliexpress.com",
    # HOM-287, owner approval 2026-11-16 (whole dry list, sensitive categories excluded)
    "mail.xing.com", "duolingo.com", "facebookmail.com", "medium.com", "cambly.com",
    "substack.com", "helion.pl", "glassdoor.com", "update.pyszne.pl", "spotify.com",
    "quora.com", "kinonh.pl", "npp.run", "news.douglas.pl", "komoot.de", "empatify.pl",
    "news.email.ikea.pl", "sg.booking.com", "klubprzedsiebiorczosci.pl", "yanosik.pl",
    "beautynews.douglas.pl", "educative.io", "snyk.io", "eyeshield.com", "travel.wizznews.com",
    "newsletteryeuro.sg.im4.pl", "dietly.pl", "mailing.doz.pl", "mailing.lot.com",
    "kombinatkonopny.pl", "discover.pinterest.com", "nvgaming.nvidia.com",
    "mail.aliexpress.com", "deals.aliexpress.com", "aliexpress.com", "renex.pl",
    "members.netflix.com", "mail.my.mediamarkt.pl", "moyaexpress.pl",
    "newarrival.aliexpress.com", "e.iqos.com", "marketing.electrolux.com", "clearly.eu",
    "ifttt.com", "siepomaga.pl", "mail.packtpub.com", "t.mail.coursera.org",
    "news.philips-hue.com", "mail.free-now.com", "notino.pl", "kiwi.com",
    "mkt.getyourguide.com", "email.deporvillage.com", "explore.pinterest.com",
    "email.philips-hue.com", "priority.facebookmail.com", "marketing.couchsurfing.com",
    "mp1.tripadvisor.com", "me.vangraaf.com", "brave.courses", "join.netflix.com",
    "notice.aqara.com", "inspire.pinterest.com", "mail.instagram.com", "mail.nordvpn.com",
    "mailing.traficar.pl", "doz.pl", "coupert.com", "devjssummit.pl", "ratemytrail.com",
    "gravityblankets.pl", "ecom1.logitech.com", "irobot.pl", "bialystokbiega.pl",
    "service.tiktok.com", "first-backer.com", "ideas.pinterest.com", "mail.omevo.com",
    "e.linkedin.com", "strava.com", "pledgebox.com", "news.omio.com", "email.heygen.com",
    "learn.heygen.com", "novodom.pl", "messaging.logitech.com", "pmail.levenger.com",
    "rides-marketing.bolt.eu", "info.rankomat.pl", "m.mail.coursera.org", "nedm.asus.com"))
ZATWIERDZONE_B = frozenset((
    "wish.com", "send.grammarly.com", "n.buyvip.com", "brainmd.com", "mailing.grono.net.pl",
    "meetup.com", "friscomail.pl", "pilot.wp.pl", "tme.eu", "info-dnia.pl", "codecademy.com",
    "huel.com", "mail.wolt.com", "mz-store.co.uk", "news.edarling.pl", "comms.evernote.com",
    "thesleepdoctor.com", "nozbe.com", "mailersp1.binance.com", "mailersp2.binance.com",
    "deallx.pl", "4developers.org.pl", "yourkit.com", "skarbnicanarodowa.pl",
    "e.circlekextra.pl",
    # HOM-287, owner approval 2026-11-16 (whole dry list, sensitive categories excluded)
    "twitter.com", "indiegogo.com", "n.westwing.pl", "additudemag.com", "amenclinics.com",
    "bounces.infopraca.pl", "mailer.netflix.com", "pluralsight.com", "email.huel.com",
    "email.meetup.com", "eu.ph.mc.philips.com", "abfoto.pl", "e.informit.net", "tactiq.io",
    "implebot.net", "nl.westwingnow.pl", "pcadvisors.pl", "sleep.me", "e.gallup.com",
    "postman.com", "kanbanprzykawie.pl", "marketing.allegro.pl", "news-luxoft.com", "vitay.pl",
    "email.withings.com", "news.tradeinn.com", "send.booksy.com", "mail.xmind.net",
    "n.infopraca.pl", "slot.org.pl", "elitehrv.com", "bizagi.com", "travis-ci.org",
    "codeschool.com", "duka.com", "make.com", "newsletter.elfadistrelec.com",
    "mail.beehiiv.com", "promos.pluralsight.com", "email2.gog.com", "player.pl", "fitline.com",
    "polar.com", "newsletter.seat.pl", "securitymag.pl", "yamatooo.net", "axence.net",
    "payscale.com", "cuisine-des-pros.com", "mail.grammarly.com", "progrupa.com", "docker.com"))

HOSTY = {"wp": "imap.wp.pl", "gmail": "imap.gmail.com", "gmail2": "imap.gmail.com",
         "gmail3": "imap.gmail.com", "outlook": "outlook.office365.com",
         "hotmail": "outlook.office365.com"}

# Subjects about an account stay in the source mailbox (owner decision 2026-11-12).
KONTO = re.compile(
    r"has[łl]|password|passwort|logow|zaloguj|log ?in\b|sign[ -]?in|rejestr|regist|aktyw|activat"
    r"|potwierd|confirm|verif|weryfik|\bkod\w*|\bcode\b|\bpin\b|bezpiecze|security|konto|account"
    r"|dost[eę]p|access|2fa|uwierzyt|authent", re.I)
# Trash folder names when the server has no \Trash special-use flag.
KOSZ_NAZWY = ("[Gmail]/Kosz", "[Gmail]/Trash", "[Gmail]/Bin", "Trash", "Kosz", "Deleted",
              "Deleted Items", "Elementy usunięte")


def _odsiew():
    import odsiew  # noqa: PLC0415 (tree parser and mail reader, shared with the triage)
    return odsiew


# --- archive scan -------------------------------------------------------------------

def stan_mbsync(katalog):
    """(FarUidValidity, {near uid: far uid}) from the folder's .mbsyncstate, or (None, {})."""
    try:
        with open(os.path.join(katalog, ".mbsyncstate"), encoding="utf-8") as f:
            linie = f.read().splitlines()
    except OSError:
        return None, {}
    far_v, mapa = None, {}
    for linia in linie:
        czesci = linia.split()
        if len(czesci) >= 2 and czesci[0] == "FarUidValidity":
            far_v = int(czesci[1])
        elif len(czesci) >= 2 and czesci[0].isdigit() and czesci[1].isdigit():
            far, near = int(czesci[0]), int(czesci[1])
            if far > 0 and near > 0:
                mapa[near] = far
    return far_v, mapa


_U = re.compile(r",U=(\d+)")


def pliki(konto):
    """Yield (folder, folder dir, file name, path) for every message of the account."""
    baza = os.path.join(POCZTA, konto)
    for root, dirs, files in os.walk(baza):
        dirs.sort()
        if os.path.basename(root) not in ("cur", "new"):
            continue
        katalog = os.path.dirname(root)
        folder = os.path.relpath(katalog, baza)
        for nazwa in sorted(files):
            yield folder, katalog, nazwa, os.path.join(root, nazwa)


def przeczytana(nazwa):
    return "S" in nazwa.rpartition(":2,")[2]


def w_drzewie(adres, drzewo):
    domena = adres.rpartition("@")[2]
    for n in drzewo.get("nadawcy", ()):
        w = n["wpis"]
        if adres == w or domena == w or domena.endswith("." + w):
            return True
    return False


def wybor(mail, domena, czytana, drzewo, od):
    """"A", "B" or None for one message (lists described in the module docstring)."""
    if domena in ZATWIERDZONE_A and od.wg_drzewa(mail, drzewo) == "szum":
        return "A"
    if domena in ZATWIERDZONE_B and mail.get("masowa") and not czytana \
            and not w_drzewie(mail["adres"], drzewo):
        return "B"
    return None


def skanuj(konta, drzewo, wlasne, do_ts, czytaj=None):
    """Return (plan entries, skip counts) for the given accounts."""
    od = _odsiew()
    czytaj = czytaj or od.wczytaj_mail
    plan, pominiete, stany = [], collections.Counter(), {}
    for konto in konta:
        for folder, katalog, nazwa, path in pliki(konto):
            if od.pomin_folder(folder):
                continue  # Trash, Spam, Sent, Drafts
            try:
                mail = czytaj(path)
                mtime = os.path.getmtime(path)
            except (OSError, ValueError):
                pominiete["nieczytelne"] += 1
                continue
            domena = mail["adres"].rpartition("@")[2]
            if not domena or mail["adres"] in wlasne:
                continue
            lista = wybor(mail, domena, przeczytana(nazwa), drzewo, od)
            if lista is None:
                continue
            if mtime >= do_ts:
                pominiete["po-zatwierdzeniu"] += 1
                continue
            if KONTO.search(mail.get("temat") or ""):
                pominiete["temat-o-koncie"] += 1
                continue
            msgid = mail.get("msgid") or ""
            if not msgid:
                pominiete["bez-message-id"] += 1
                continue
            if katalog not in stany:
                stany[katalog] = stan_mbsync(katalog)
            far_v, mapa = stany[katalog]
            m = _U.search(nazwa)
            far = mapa.get(int(m.group(1))) if m else None
            if not far or not far_v:
                pominiete["bez-uid-serwera"] += 1
                continue
            plan.append({"konto": konto, "folder": folder, "plik": nazwa.partition(":2,")[0],
                         "uid": far, "uidvalidity": far_v, "msgid": msgid,
                         "domena": domena, "lista": lista})
    return plan, pominiete


def podsumuj(plan, pominiete, wypisz=print, top=15):
    """Counts only: per list, account and sender domain."""
    for lista in ("A", "B"):
        wpisy = [p for p in plan if p["lista"] == lista]
        dom = collections.Counter(p["domena"] for p in wpisy)
        wypisz(f"Lista {lista}: {len(wpisy)} wiadomości, {len(dom)} domen")
        wypisz("  konta: " + ", ".join(f"{k} {n}" for k, n in sorted(
            collections.Counter(p["konto"] for p in wpisy).items())))
        wypisz("  największe: " + ", ".join(f"{d} {n}" for d, n in dom.most_common(top)))
    wypisz(f"Razem: {len(plan)}")
    if pominiete:
        wypisz("Pominięte: " + ", ".join(f"{k} {n}" for k, n in sorted(pominiete.items())))


def zapisz_plan(plan, pominiete):
    os.makedirs(WYNIKI, exist_ok=True)
    tmp = PLAN + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"utworzono": time.time(), "do_dnia": DO_DNIA, "wpisy": plan,
                   "pominiete": dict(pominiete)}, f, ensure_ascii=False)
    os.replace(tmp, PLAN)


def wczytaj_plan():
    with open(PLAN, encoding="utf-8") as f:
        return json.load(f)


# --- IMAP ---------------------------------------------------------------------------

def mutf7_dekoduj(nazwa):
    """IMAP modified UTF-7 (RFC 3501 5.1.3) to str."""
    out, i = [], 0
    while i < len(nazwa):
        if nazwa[i] == "&":
            j = nazwa.index("-", i)
            if j == i + 1:
                out.append("&")
            else:
                b64 = nazwa[i + 1:j].replace(",", "/")
                b64 += "=" * (-len(b64) % 4)
                import base64  # noqa: PLC0415
                out.append(base64.b64decode(b64).decode("utf-16-be"))
            i = j + 1
        else:
            out.append(nazwa[i])
            i += 1
    return "".join(out)


_LIST = re.compile(r'\((?P<flagi>[^)]*)\) (?:"(?P<sep>[^"]*)"|NIL) (?P<nazwa>.+)')


def foldery(imap):
    """{local folder path: (raw server name, flags)}; local paths use "/" like mbsync Verbatim."""
    typ, dane = imap.list()
    if typ != "OK":
        raise RuntimeError("LIST nie powiódł się")
    wynik = {}
    for linia in dane:
        if isinstance(linia, tuple):  # literal name
            linia = linia[0] + linia[1]
        m = _LIST.match(linia.decode("utf-8", "replace"))
        if not m:
            continue
        surowa = m.group("nazwa").strip()
        if surowa.startswith('"') and surowa.endswith('"'):
            surowa = surowa[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        sep = m.group("sep") or "/"
        lokalna = mutf7_dekoduj(surowa).replace(sep, "/") if sep != "/" else mutf7_dekoduj(surowa)
        wynik[lokalna] = (surowa, m.group("flagi"))
    return wynik


def kosz(mapa):
    """Raw server name of the Trash folder: the \\Trash flag first, then known names."""
    for lokalna, (surowa, flagi) in mapa.items():
        if "\\trash" in flagi.lower():
            return surowa
    for nazwa in KOSZ_NAZWY:
        if nazwa in mapa:
            return mapa[nazwa][0]
    return None


def cytuj(nazwa):
    return '"' + nazwa.replace("\\", "\\\\").replace('"', '\\"') + '"'


def polacz(konto, imap_cls=imaplib.IMAP4_SSL):
    import poczta  # noqa: PLC0415 (secrets, OAuth token refresh)
    login = os.environ.get(f"POCZTA_{konto.upper()}_LOGIN", "").strip()
    if not login:
        raise RuntimeError(f"{konto}: brak loginu w .env")
    # timeout: without it a silent server blocks a read forever (HOM-173, sprawdz hung 2 h)
    imap = imap_cls(HOSTY[konto], 993, ssl_context=ssl.create_default_context(), timeout=120)
    if poczta.ACCOUNTS[konto] == "oauth":
        tok = poczta.token(konto)
        imap.authenticate("XOAUTH2", lambda _: f"user={login}\x01auth=Bearer {tok}\x01\x01".encode())
    else:
        with open(poczta.plik_sekretu(konto), encoding="utf-8") as f:
            imap.login(login, f.read().strip())
    return imap


_MSGID = re.compile(rb"UID (\d+)")


def msgidy(imap, uidy):
    """{server uid: Message-ID} without setting \\Seen (BODY.PEEK)."""
    wynik = {}
    for i in range(0, len(uidy), PACZKA):
        zbior = ",".join(str(u) for u in uidy[i:i + PACZKA])
        typ, dane = imap.uid("FETCH", zbior, "(UID BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
        if typ != "OK":
            raise RuntimeError("FETCH nie powiódł się")
        for el in dane:
            if not isinstance(el, tuple):
                continue
            m = _MSGID.search(el[0])
            if not m:
                continue
            msg = email.message_from_bytes(el[1], policy=email.policy.default)
            wynik[int(m.group(1))] = re.sub(r"\s+", " ", str(msg.get("Message-ID", "") or "")).strip()
    return wynik


def mozliwosci(imap):
    """Capabilities after login (they can differ from the greeting)."""
    typ, dane = imap.capability()
    if typ != "OK" or not dane:
        return set()
    tekst = dane[0].decode() if isinstance(dane[0], bytes) else str(dane[0])
    return set(tekst.upper().split())


def uidvalidity(imap):
    typ, dane = imap.response("UIDVALIDITY")
    return int(dane[0]) if dane and dane[0] else None


def przenies_uidy(imap, uidy, cel, capab):
    """Move to the Trash: MOVE (RFC 6851), else COPY + \\Deleted + UID EXPUNGE (UIDPLUS) so
    only these messages leave the folder. No other way is allowed."""
    zbior = ",".join(str(u) for u in uidy)
    if "MOVE" in capab:
        typ, _ = imap.uid("MOVE", zbior, cytuj(cel))
        return typ == "OK"
    if "UIDPLUS" not in capab:
        raise RuntimeError("serwer nie ma MOVE ani UIDPLUS: przenoszenie wstrzymane")
    typ, _ = imap.uid("COPY", zbior, cytuj(cel))
    if typ != "OK":
        return False
    imap.uid("STORE", zbior, "+FLAGS.SILENT", "(\\Deleted)")
    typ, _ = imap.uid("EXPUNGE", zbior)
    if typ != "OK":
        # Leave no \Deleted flag behind: a later expunge by any client would remove them.
        imap.uid("STORE", zbior, "-FLAGS.SILENT", "(\\Deleted)")
        return False
    return True


def zwolnij(imap, capab, zapis):
    """Leave the selected folder. Never CLOSE after a read-write SELECT: CLOSE expunges every
    message flagged \\Deleted, also ones flagged by other clients. UNSELECT (RFC 3691) leaves
    without expunge; without it the next SELECT or LOGOUT deselects without expunge too."""
    if not zapis:
        imap.close()          # read-only (EXAMINE): CLOSE never expunges
    elif "UNSELECT" in capab:
        imap.unselect()


def dopisz(wpis):
    os.makedirs(WYNIKI, exist_ok=True)
    with open(DZIENNIK, "a", encoding="utf-8") as f:
        f.write(json.dumps(wpis, ensure_ascii=False) + "\n")


def przenies(konto, wpisy, tak=False, imap=None, wypisz=print, now=time.time):
    """Move the plan entries of one account. Returns a Counter of outcomes."""
    wynik = collections.Counter()
    if not wpisy:
        wypisz(f"{konto}: nic do przeniesienia")
        return wynik
    imap = imap or polacz(konto)
    try:
        capab = mozliwosci(imap)
        mapa = foldery(imap)
        cel = kosz(mapa)
        if not cel:
            raise RuntimeError(f"{konto}: nie znaleziono Kosza na serwerze")
        wypisz(f"{konto}: Kosz „{mutf7_dekoduj(cel)}”, "
               + ("MOVE" if "MOVE" in capab else "COPY + UID EXPUNGE" if "UIDPLUS" in capab
                  else "brak MOVE i UIDPLUS"))
        po_folderach = collections.defaultdict(list)
        for w in wpisy:
            po_folderach[w["folder"]].append(w)
        for folder, lista in sorted(po_folderach.items()):
            if folder not in mapa:
                wynik["brak-folderu"] += len(lista)
                continue
            if mapa[folder][0] == cel:
                continue
            typ, _ = imap.select(cytuj(mapa[folder][0]), readonly=not tak)
            if typ != "OK":
                wynik["brak-folderu"] += len(lista)
                continue
            uv = uidvalidity(imap)
            dobre = [w for w in lista if w["uidvalidity"] == uv]
            wynik["inna-uidvalidity"] += len(lista) - len(dobre)
            serwer = msgidy(imap, [w["uid"] for w in dobre])
            zgodne = []
            for w in dobre:
                if w["uid"] not in serwer:
                    wynik["nie-ma-na-serwerze"] += 1
                elif serwer[w["uid"]] != w["msgid"]:
                    wynik["inny-message-id"] += 1
                else:
                    zgodne.append(w)
            for i in range(0, len(zgodne), PACZKA):
                paczka = zgodne[i:i + PACZKA]
                if not tak:
                    wynik["do-przeniesienia"] += len(paczka)
                    continue
                ok = przenies_uidy(imap, [w["uid"] for w in paczka], cel, capab)
                for w in paczka:
                    dopisz({"ts": now(), "konto": konto, "folder": folder, "kosz": cel,
                            "uid": w["uid"], "plik": w["plik"], "msgid": w["msgid"],
                            "domena": w["domena"], "lista": w["lista"], "ok": ok})
                wynik["przeniesione" if ok else "blad-przeniesienia"] += len(paczka)
            zwolnij(imap, capab, tak)
    finally:
        try:
            imap.logout()
        except Exception:  # noqa: BLE001 (logout after an error must not hide it)
            pass
    wypisz(f"{konto}: " + ", ".join(f"{k} {n}" for k, n in sorted(wynik.items())))
    return wynik


def wybierz(plan, konto, domena=None, limit=None, przeniesione=()):
    wpisy = [w for w in plan["wpisy"] if w["konto"] == konto
             and (domena is None or w["domena"] == domena or w["domena"].endswith("." + domena))
             and (w["konto"], w["folder"], w["uid"]) not in przeniesione]
    return wpisy[:limit] if limit else wpisy


def dziennik():
    try:
        with open(DZIENNIK, encoding="utf-8") as f:
            return [json.loads(linia) for linia in f if linia.strip()]
    except OSError:
        return []


def pliki_archiwum(konto, folder):
    """Archive file names of a folder without the flag suffix (one listing per folder)."""
    nazwy = set()
    for sub in ("cur", "new"):
        try:
            nazwy.update(n.partition(":2,")[0] for n in os.listdir(os.path.join(POCZTA, konto, folder, sub)))
        except OSError:
            pass
    return nazwy


def szukaj_w_folderze(imap, folder_surowy, msgidy_):
    """Of the given Message-IDs, the set that exists in the folder (None if it cannot be selected).

    One SELECT and a bulk header FETCH per folder: a SEARCH per message took ~1 s each on
    Gmail (HOM-173)."""
    typ, _ = imap.select(cytuj(folder_surowy), readonly=True)
    if typ != "OK":
        return None
    try:
        typ, dane = imap.uid("SEARCH", "ALL")
        uidy = [int(x) for x in dane[0].split()] if typ == "OK" and dane and dane[0] else []
        print(f"  {folder_surowy}: {len(uidy)} wiadomości", flush=True)
        return set(msgidy(imap, uidy).values()) & set(msgidy_)
    finally:
        imap.close()


def sprawdz(konto, imap=None, wypisz=print):
    wpisy = [w for w in dziennik() if w["konto"] == konto and w.get("ok")]
    wynik = collections.Counter()
    if not wpisy:
        wypisz(f"{konto}: brak przeniesionych wiadomości w dzienniku")
        return wynik
    imap = imap or polacz(konto)
    try:
        mapa = foldery(imap)
        archiwum = {}
        do_serwera = []
        for w in wpisy:
            if w["folder"] not in archiwum:
                archiwum[w["folder"]] = pliki_archiwum(konto, w["folder"])
            wynik["w-archiwum" if w["plik"] in archiwum[w["folder"]] else "BRAK-W-ARCHIWUM"] += 1
            if '"' in w["msgid"] or "\\" in w["msgid"]:
                wynik["nie-sprawdzone-na-serwerze"] += 1
                continue
            do_serwera.append(w)
        kosze = {}
        for kosz in {w["kosz"] for w in do_serwera}:
            kosze[kosz] = szukaj_w_folderze(imap, kosz, sorted({w["msgid"] for w in do_serwera if w["kosz"] == kosz}))
        zrodla = {}
        for w in do_serwera:
            zrodlo = mapa.get(w["folder"], (None,))[0]
            if zrodlo:
                zrodla.setdefault(zrodlo, set()).add(w["msgid"])
        znalezione_zrodlo = {z: szukaj_w_folderze(imap, z, sorted(ids)) for z, ids in zrodla.items()}
        for w in do_serwera:
            wynik["w-koszu" if w["msgid"] in (kosze[w["kosz"]] or ()) else "NIE-MA-W-KOSZU"] += 1
            zrodlo = mapa.get(w["folder"], (None,))[0]
            if zrodlo and w["msgid"] in (znalezione_zrodlo.get(zrodlo) or ()):
                wynik["NADAL-W-FOLDERZE"] += 1
    finally:
        try:
            imap.logout()
        except Exception:  # noqa: BLE001
            pass
    wypisz(f"{konto}: " + ", ".join(f"{k} {n}" for k, n in sorted(wynik.items())))
    return wynik


# --- CLI ----------------------------------------------------------------------------

def main(argv):
    od = _odsiew()
    p = argparse.ArgumentParser(prog="sprzatanie", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan")
    pr = sub.add_parser("przenies")
    pr.add_argument("konto", choices=sorted(HOSTY))
    pr.add_argument("--domena")
    pr.add_argument("--limit", type=int)
    pr.add_argument("--tak", action="store_true", help="naprawdę przenieś (bez: na sucho)")
    sp = sub.add_parser("sprawdz")
    sp.add_argument("konto", choices=sorted(HOSTY))
    a = p.parse_args(argv)
    if a.cmd == "plan":
        drzewo, blad = od.drzewo_z_pliku()
        if blad:
            print(blad, file=sys.stderr)
            return 1
        do_ts = datetime.datetime.fromisoformat(DO_DNIA).timestamp()
        konta = [k for k in HOSTY if os.environ.get(f"POCZTA_{k.upper()}_LOGIN", "").strip()
                 or os.path.isdir(os.path.join(POCZTA, k))]
        plan, pominiete = skanuj(konta, drzewo, od.wlasne_adresy(), do_ts)
        zapisz_plan(plan, pominiete)
        podsumuj(plan, pominiete)
        return 0
    if a.cmd == "przenies":
        zrobione = {(w["konto"], w["folder"], w["uid"]) for w in dziennik() if w.get("ok")}
        wpisy = wybierz(wczytaj_plan(), a.konto, a.domena, a.limit, zrobione)
        if not a.tak:
            print("NA SUCHO (bez --tak): nic nie zostanie przeniesione")
        przenies(a.konto, wpisy, tak=a.tak)
        return 0
    wynik = sprawdz(a.konto)
    return 1 if any(k.isupper() for k in wynik) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
