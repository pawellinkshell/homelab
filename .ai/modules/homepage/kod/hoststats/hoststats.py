#!/usr/bin/env python3
"""hoststats — zbieracz stanu hostów PVE dla kafelków Homepage (HOM-35).

Co minutę odpytuje Glances i API PVE obu hostów, zapisuje temperaturę CPU
i poziom baterii do SQLite (historia 8 dni) i udostępnia gotowe, opisane
po polsku wartości pod http://hoststats:8080/api/<host>.

Aktualizacje (HOM-42): przyjmuje raporty update-report z hostów PVE
(POST /api/report/<host>, tylko z adresu danego hosta), czyta obrazy z What's Up
Docker i najnowsze wydania z GitHuba; opisy dla kafelków: GET /api/updates/<usługa>,
a wiersze kafelków zbiorczych (HOM-240): GET /api/updates/systemy i /api/updates/aplikacje.
Port 8080 jest opublikowany na 192.168.51.26 (CT 109, HOM-367), żeby hosty mogły wysłać raport,
a przeglądarka z otwartym panelem mogła odczytać podsumowanie.

Pliki stanu aplikacji z CT 101 (HOM-367): wątek stan_collector co minutę pobiera
HOSTSTATS_STAN_URL (metryki-stan w CT 101) i zapisuje pliki w HOSTSTATS_STAN_KOPIA; czytniki
poczty, banku, terminów, zrzutów i zdrowia czytają tę kopię jak dawniej montowane katalogi.

Zdrowie (HOM-278): GET /api/zdrowie — ostatnie udane pobranie z każdego źródła.
Modules (HOM-1992): GET /api/moduly — the state every module publishes, one tile for all.
Zrzuty baz przed kopią poza domem (HOM-250): GET /api/zrzuty. Kopia poza domem (HOM-251):
GET /api/poza-domem. Karty sieciowe Lenovo (HOM-649): GET /api/lacze. Ostatni vzdump (HOM-444): GET /api/vzdump — ten sam odczyt i progi co linia kopii w /api/summary.
Podsumowanie (HOM-138): GET /api/summary — jedna linia na obszar (hosty, sieć, kopia, aktualizacje,
poczta) dla kafelka „Stan homelabu” i liczniki dla pozycji menu panelu.

Dostępność ASUS-a dla Gatusa (HOM-308): GET /api/asus/dostepnosc/<pve|pbs>; od HOM-608 Gatus
dostaje wyniki wpychane (asus_gatus_pusher), tylko gdy ASUS działa albo jest okno backupu;
od HOM-609 także ping CT 201 (kopia iPhone'a na ASUS-ie).
Zwięzłe kafelki (HOM-242): GET /api/asus/wiersze, /api/pbs (dane PBS zapamiętane nocą, własny token
HOSTSTATS_PBS_TOKEN_*), /api/pbs/grupa/<id>, /api/terminy/wiersze i strony /szczegoly/<pozycja>.
Paragony (HOM-331): GET /api/paragony — liczby automatu paragonów z terminy.json.
Panel „Dom” (HOM-245): GET /api/dom — jedna linia stanu aplikacji rodziny z sond Gatusa.

Do zrobienia dla mnie (HOM-244): GET /api/dla-mnie — co czeka na właściciela (Linear, GitHub, terminy,
zgody banków, aktualizacje do kliknięcia); Linear i GitHub osobnymi kluczami tylko do odczytu.

Sekrety czyta ze zmiennych środowiskowych (te same co Homepage, z .env):
HOMEPAGE_VAR_GLANCES_PASSWORD, HOMEPAGE_VAR_PVE_TOKEN_*, HOMEPAGE_VAR_ASUS_PVE_TOKEN_*.
Tylko odczyt: Glances (sensors, fs) i PVE (PVEAuditor; zajętość CT z listy, VM z agenta QEMU, HOM-293).

Układ kodu (HOM-448): tu serwer HTTP (Handler), start wątków i kafelki CT (LXC_TILES); dziedziny w
dziedziny/*.py (hosty, kopie, aktualizacje, uslugi, podsumowanie; narzędzia w wspolne.py). Nowy moduł
= wpis w manifest.json; pve-op wdraża najwyżej 40 plików na stos, więc lepiej rozbudować istniejący.
"""
import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# HOM-627: CT 109 runs in UTC and its /etc/localtime is mounted here, so every „HH:MM” on the tiles
# (e.g. bank „pobrano” 04:30 instead of 05:30) was UTC. A POSIX rule for Polish time needs no zoneinfo
# files (alpine image); an explicit TZ from compose still wins.
os.environ.setdefault("TZ", "CET-1CEST,M3.5.0,M10.5.0/3")
time.tzset()

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # moduły obok, także przy imporcie z testów
import wykresy  # noqa: E402 — wykresy historii 24 h / 7 dni (HOM-243)
from dziedziny import aktualizacje  # noqa: E402
from dziedziny.aktualizacje import (  # noqa: E402
    REPORT_MAX, REPORT_SOURCES, UPDATE_TILES, details_html, render_apps, render_systems, render_updates,
    save_report, updates_collector)
from dziedziny.hosty import (  # noqa: E402
    BATT_LOW, DISK_CRIT, DISK_WARN, HOSTS, LATENCY_WARN, TEMP_HOT, TEMP_WARM, collector, nic_render, render, router_render)
from dziedziny.kopie import (  # noqa: E402
    ASUS_PORTS, asus_availability, asus_gatus_pusher, dumps_render, host_rows, offsite_render, pbs_collector, pbs_group, pbs_render)
from dziedziny.podsumowanie import (  # noqa: E402
    HOST_NAMES, agents_render, dla_collector, dla_render, summary_render, vzdump_render)
from dziedziny.uslugi import (  # noqa: E402
    dom_render, fin_balances, fin_banks, fin_loans, fin_loans_summary, fin_render, health_render, mail_render,
    modules_render, receipts_render, spliit_render, term_ha, term_render, term_rows)
from dziedziny.wspolne import PANEL_ORIGINS, STAN_URL, cors, db, logo_svg, stan_collector  # noqa: E402

# --- kafelki kontenerów LXC ------------------------------------------------------------
# Nowy CT = wpis tutaj (.ai/platform/engine/checks/kod/check_homepage.py czyta LXC_TILES z tego pliku) i kafelek w
# config/services.yaml; ustaw_kontenery przekazuje listę do dziedziny/aktualizacje.py.
LXC_TILES = {"ct101": "101", "ct102": "102", "ct103": "103", "ct104": "104", "ct105": "105", "ct106": "106",
             "ct107": "107", "ct108": "108", "ct109": "109", "ct110": "110",
             "ct201": "201"}
# CT na ASUS-ie (węzeł pbs): dane z raportu „pbs”, który przychodzi tylko nocą (HOM-120).
LXC_ON_ASUS = {"201"}
# CT celowo wyłączone do czasu zadania (HOM-425): wiersz „Systemy” mówi „w przygotowaniu”, nie „nie działa”.
# Usuń wpis, gdy CT ruszy (CT 106 NAS: HOM-281).
LXC_PLANNED = {"106": "HOM-281"}
aktualizacje.ustaw_kontenery(LXC_TILES, LXC_ON_ASUS, LXC_PLANNED)


# --- HTTP -----------------------------------------------------------------------

def chart_page(path):
    """Strona z wykresami historii dla widżetu iframe panelu (HOM-243)."""
    limits = {"temp": (TEMP_WARM, TEMP_HOT), "batt": BATT_LOW, "lat": LATENCY_WARN, "disk": (DISK_WARN, DISK_CRIT)}
    hosts = [(h, HOST_NAMES.get(h, h), cfg["sleeps"]) for h, cfg in HOSTS.items()]
    return wykresy.page(path, db, limits, hosts, " ".join(PANEL_ORIGINS))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parts = self.path.strip("/").split("/")
        if parts == ["health"]:
            return self._send(200, {"ok": True})
        if len(parts) == 2 and parts[0] == "logo" and re.fullmatch(r"[a-z0-9-]{1,40}\.svg", parts[1]):
            # logo banków i firm dla kafelków (HOM-536/537); doba w pamięci przeglądarki
            return self._send_raw(200, logo_svg(parts[1][:-4]).encode(), {
                "Content-Type": "image/svg+xml; charset=utf-8", "Cache-Control": "max-age=86400",
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})
        if parts[0] == "wykres":
            return self._send_raw(*chart_page(self.path))
        if parts == ["api", "router"]:
            return self._send(200, router_render())
        if parts == ["api", "poczta"]:
            return self._send(200, mail_render())
        if parts == ["api", "finanse"]:
            return self._send(200, fin_render())
        if parts == ["api", "finanse", "banki"]:
            # kafelki banków wstawia custom.js z przeglądarki (HOM-537), więc CORS jak przy /api/summary
            return self._send(200, fin_banks(), cors(self.headers.get("Origin")))
        if parts == ["api", "finanse", "salda"]:
            # salda kont z Firefly per bank i konto (HOM-539): kafelek Firefly (customapi) i lista z custom.js
            return self._send(200, fin_balances(), cors(self.headers.get("Origin")))
        if parts == ["api", "finanse", "kredyty"]:
            # kafelki kredytów wstawia custom.js (HOM-540), więc CORS jak przy /api/finanse/banki
            return self._send(200, fin_loans(), cors(self.headers.get("Origin")))
        if parts == ["api", "finanse", "kredyty", "razem"]:
            return self._send(200, fin_loans_summary())
        if parts == ["api", "lacze"]:
            # metryki kart sieciowych Lenovo (HOM-649): rozwijane listy wstawia custom.js, więc CORS
            return self._send(200, nic_render(), cors(self.headers.get("Origin")))
        if parts == ["api", "zrzuty"]:
            return self._send(200, dumps_render())
        if parts == ["api", "zdrowie"]:
            return self._send(200, health_render())
        if parts == ["api", "moduly"]:
            return self._send(200, modules_render())
        if parts == ["api", "dom"]:
            return self._send(200, dom_render())
        if parts == ["api", "poza-domem"]:
            return self._send(200, offsite_render())
        if parts == ["api", "vzdump"]:
            return self._send(200, vzdump_render())
        if parts == ["api", "terminy"]:
            return self._send(200, term_render())
        if parts == ["api", "terminy", "wiersze"]:
            return self._send(200, term_rows())
        if parts == ["api", "spliit"]:
            return self._send(200, spliit_render())
        if parts == ["api", "paragony"]:
            return self._send(200, receipts_render())
        if parts == ["api", "asus", "wiersze"]:
            return self._send(200, host_rows("asus"))
        if len(parts) == 4 and parts[:3] == ["api", "asus", "dostepnosc"] and parts[3] in ASUS_PORTS:
            return self._send(*asus_availability(parts[3]))
        if parts == ["api", "pbs"]:
            return self._send(200, pbs_render())
        if len(parts) == 4 and parts[:3] == ["api", "pbs", "grupa"]:
            return self._send(200, pbs_group(parts[3]))
        if len(parts) == 2 and parts[0] == "szczegoly":
            page = details_html(parts[1])
            if page is None:
                return self._send(404, {"error": "nieznana pozycja"})
            return self._send_html(page)
        if parts == ["api", "terminy", "ha"]:
            return self._send(200, term_ha())
        if parts == ["api", "dla-mnie"]:
            return self._send(200, dla_render())
        if parts == ["api", "agenci"]:
            return self._send(200, agents_render())
        if parts == ["api", "summary"]:
            # custom.js panelu czyta to z przeglądarki (inny port niż Homepage), stąd CORS tylko tutaj
            return self._send(200, summary_render(), cors(self.headers.get("Origin")))
        if len(parts) == 2 and parts[0] == "api" and parts[1] in HOSTS:
            return self._send(200, render(parts[1]))
        if parts == ["api", "updates", "systemy"]:
            return self._send(200, render_systems())
        if parts == ["api", "updates", "aplikacje"]:
            return self._send(200, render_apps())
        if len(parts) == 3 and parts[:2] == ["api", "updates"] and parts[2] in UPDATE_TILES:
            return self._send(200, render_updates(parts[2]))
        return self._send(404, {"error": "nieznana ścieżka"})

    def do_POST(self):
        parts = self.path.strip("/").split("/")
        if not (len(parts) == 3 and parts[:2] == ["api", "report"] and parts[2] in REPORT_SOURCES):
            return self._send(404, {"error": "nieznana ścieżka"})
        host = parts[2]
        if self.client_address[0] != REPORT_SOURCES[host]:
            return self._send(403, {"error": "raport tylko z adresu hosta"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if not 0 < length <= REPORT_MAX:
            return self._send(413, {"error": "zły rozmiar raportu"})
        try:
            save_report(host, self.rfile.read(length))
        except (ValueError, OSError) as e:
            return self._send(400, {"error": str(e)[:200]})
        return self._send(200, {"ok": True})

    def _send(self, code, body, headers=None):
        raw = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_raw(self, code, raw, headers):
        self.send_response(code)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_html(self, page):
        raw = page.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    db().close()
    if STAN_URL:
        threading.Thread(target=stan_collector, daemon=True).start()
    threading.Thread(target=collector, daemon=True).start()
    threading.Thread(target=updates_collector, daemon=True).start()
    threading.Thread(target=dla_collector, daemon=True).start()
    threading.Thread(target=pbs_collector, daemon=True).start()
    threading.Thread(target=asus_gatus_pusher, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
