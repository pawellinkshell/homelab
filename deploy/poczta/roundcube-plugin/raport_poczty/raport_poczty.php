<?php
/**
 * Full mail triage report as a webmail page (HOM-152).
 *
 * odsiew writes /opt/poczta/stan/raport/pelny.json (mounted read-only at /raport). This plugin
 * adds the task "raport": ./?_task=raport shows every label of the last report, and
 * ./?_task=raport&_action=otworz&_id=<id> finds that message in the archive by Message-ID and
 * opens it in the webmail. Plugin tasks need the Roundcube login like every other task, so
 * without a login nobody sees a sender or a subject; after the login Roundcube returns to the
 * report (the login form keeps the query string). The iPhone notification links here.
 *
 * The file is data written from untrusted mail: every value is escaped on output and the
 * message link carries only an id that is looked up in the file, never a mailbox or header.
 */
class raport_poczty extends rcube_plugin
{
    const PLIK = '/raport/pelny.json';

    public function init()
    {
        $this->register_task('raport');
        $this->register_action('index', [$this, 'pokaz']);
        $this->register_action('otworz', [$this, 'otworz']);
    }

    private function dane()
    {
        $plik = rcube::get_instance()->config->get('raport_poczty_plik', self::PLIK);
        $tekst = @file_get_contents($plik);
        $dane = $tekst === false ? null : json_decode($tekst, true);
        return is_array($dane) ? $dane : null;
    }

    private static function q($v)
    {
        return htmlspecialchars((string) $v, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    }

    private static function url_ok($u)
    {
        return is_string($u) && preg_match('~^https?://[\w.:-]+/[\w/.-]*$~D', $u) === 1;
    }

    private static function link($u, $tekst)
    {
        return '<a href="' . self::q($u) . '" target="_blank" rel="noopener noreferrer">'
            . self::q($tekst) . '</a>';
    }

    private function wyslij_strone($tytul, $tresc)
    {
        $rc = rcube::get_instance();
        header('Content-Type: text/html; charset=utf-8');
        header('Cache-Control: no-store, private');
        header('X-Robots-Tag: noindex, nofollow');
        header("Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; "
            . "img-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'");
        $poczta = self::q($rc->url(['_task' => 'mail']));
        echo '<!doctype html><html lang="pl"><head><meta charset="utf-8">'
            . '<meta name="viewport" content="width=device-width, initial-scale=1">'
            . '<title>' . self::q($tytul) . '</title><style>'
            . ':root{color-scheme:light dark;--t:#1d1d1f;--s:#6e6e73;--b:#fff;--l:#d2d2d7;--a:#0a66c2}'
            . '@media (prefers-color-scheme:dark){:root{--t:#f5f5f7;--s:#a1a1a6;--b:#1c1c1e;--l:#3a3a3c;--a:#64a8ff}}'
            . 'body{margin:0;padding:12px 16px 40px;font:15px/1.4 -apple-system,system-ui,sans-serif;'
            . 'color:var(--t);background:var(--b);max-width:900px}'
            . 'h1{font-size:18px;margin:4px 0 2px}h2{font-size:16px;margin:22px 0 6px}'
            . '.m{color:var(--s);font-size:13px}a{color:var(--a);text-decoration:none}'
            . 'ul{list-style:none;margin:0;padding:0}li{padding:7px 0;border-bottom:1px solid var(--l)}'
            . '.t{overflow-wrap:anywhere}details{margin-top:6px}summary{cursor:pointer}'
            . 'nav{margin-bottom:6px}</style></head><body>'
            . '<nav class="m"><a href="' . $poczta . '">← Poczta</a></nav>'
            . $tresc . '</body></html>';
        exit;
    }

    public function pokaz()
    {
        $d = $this->dane();
        if (!$d) {
            $this->wyslij_strone('Raport poczty', '<h1>Raport poczty</h1>'
                . '<p>Brak raportu. Pierwszy powstanie po najbliższym raporcie dziennym '
                . '(po 07:00).</p>');
        }
        $rc = rcube::get_instance();
        // the period is formatted by odsiew in the host's local time (PHP may run in UTC)
        $h = '<h1>' . self::q($d['tytul'] ?? 'Poczta') . '</h1><div class="m">Poczta oceniona '
            . self::q($d['okres'] ?? '') . '</div>';
        if (rcube_utils::get_input_string('_blad', rcube_utils::INPUT_GET) === 'brak') {
            $h .= '<p>Nie znaleziono tej wiadomości w archiwum (zmieniła folder albo nie ma '
                . 'nagłówka Message-ID). Wyszukaj ją w poczcie po temacie.</p>';
        }
        if (!empty($d['terminy']) && is_array($d['terminy'])) {
            $h .= '<h2>Terminy z dokumentów</h2><ul>';
            foreach ($d['terminy'] as $linia) {
                $h .= '<li class="t">' . self::q($linia) . '</li>';
            }
            $h .= '</ul>';
        }
        // mail documents Firefly could not link by itself (HOM-217), folded; links checked again
        $dok = is_array($d['dokumenty_firefly'] ?? null) ? $d['dokumenty_firefly'] : [];
        if ((int) ($dok['liczba'] ?? 0) > 0) {
            $pozycje = is_array($dok['pozycje'] ?? null) ? $dok['pozycje'] : [];
            $h .= '<details><summary><b>🧾 Dokumenty z poczty do decyzji w Firefly ('
                . (int) $dok['liczba'] . ')</b></summary><ul>';
            foreach ($pozycje as $p) {
                $linki = [];
                if (self::url_ok($p['dokument'] ?? null)) {
                    $linki[] = self::link($p['dokument'], 'dokument');
                }
                $kand = is_array($p['kandydaci'] ?? null) ? $p['kandydaci'] : [];
                foreach (array_values($kand) as $i => $u) {
                    if (self::url_ok($u)) {
                        $linki[] = self::link($u, 'transakcja ' . ($i + 1));
                    }
                }
                $h .= '<li><div class="t">' . self::q($p['tekst'] ?? '') . '</div>'
                    . ($linki ? '<div class="m">' . implode(' · ', $linki) . '</div>' : '') . '</li>';
            }
            if ((int) $dok['liczba'] > count($pozycje)) {
                $h .= '<li class="m">… i ' . ((int) $dok['liczba'] - count($pozycje)) . ' więcej</li>';
            }
            $h .= '</ul><p class="m">Połączenie ręczne: edytuj transakcję w Firefly i wklej link '
                . 'do dokumentu w pole adresu zewnętrznego (external URL).</p></details>';
        }
        // subscriptions found in mail (HOM-202): running and failed first, folded
        $subs = is_array($d['subskrypcje'] ?? null) ? $d['subskrypcje'] : [];
        if ($subs) {
            $h .= '<details><summary><b>🔁 Subskrypcje (' . count($subs) . ')</b></summary><ul>';
            foreach ($subs as $u) {
                $klasa = in_array($u['status'] ?? '', ['aktywna', 'nieudana'], true) ? 't' : 'm';
                $h .= '<li class="' . $klasa . '">' . self::q($u['linia'] ?? '') . '</li>';
            }
            $h .= '</ul></details>';
        }
        foreach (($d['sekcje'] ?? []) as $s) {
            $pozycje = is_array($s['pozycje'] ?? null) ? $s['pozycje'] : [];
            $tytul = self::q(($s['ikona'] ?? '') . ' ' . ($s['nazwa'] ?? '') . ' ('
                . (int) ($s['liczba'] ?? 0) . ')');
            $lista = '<ul>';
            foreach ($pozycje as $p) {
                $temat = self::q($p['temat'] ?? '');
                if (!empty($p['msgid']) && !empty($p['mbox']) && !empty($p['id'])) {
                    $url = $rc->url(['_task' => 'raport', '_action' => 'otworz',
                        '_id' => (string) $p['id']], false, false, true);
                    $temat = '<a href="' . self::q($url) . '">' . $temat . '</a>';
                }
                // pay of a job offer first: the list is sorted by it (HOM-169)
                $placa = empty($p['placa']) ? '' : '<b>' . self::q($p['placa']) . '</b> · ';
                $lista .= '<li><div class="t">' . $temat . '</div><div class="m">' . $placa
                    . self::q($p['od'] ?? '') . ' · ' . self::q($p['skrzynka'] ?? '') . ' · '
                    . self::q($p['data'] ?? '') . '</div></li>';
            }
            if ((int) ($s['liczba'] ?? 0) > count($pozycje)) {
                $lista .= '<li class="m">… i ' . ((int) $s['liczba'] - count($pozycje))
                    . ' więcej</li>';
            }
            $lista .= '</ul>';
            // what needs attention is open, the bulk groups are folded
            $otwarte = in_array($s['etykieta'] ?? '', ['do-zrobienia', 'wazne', 'podejrzane',
                'ludzie', 'rachunki', 'urzedy', 'podroze', 'okazja', 'porzucone', 'niepewne'], true);
            $h .= $otwarte ? '<h2>' . $tytul . '</h2>' . $lista
                : '<details><summary><b>' . $tytul . '</b></summary>' . $lista . '</details>';
        }
        $h .= '<h2>Jakość ocen Jev</h2><div class="m">Niepewne dziennie (14 dni): ';
        $dni = [];
        foreach (($d['niepewne_dni'] ?? []) as $x) {
            $dni[] = self::q(substr((string) ($x[0] ?? ''), 5)) . ': ' . (int) ($x[1] ?? 0);
        }
        $h .= ($dni ? implode(', ', $dni) : 'brak') . '. Średnio w tygodniu przed raportem: '
            . self::q(str_replace('.', ',', (string) ($d['niepewne_srednio'] ?? 0))) . '.</div>';
        if (!empty($d['probka']['plik'])) {
            $h .= '<p>📝 Nowa próbka do oceny: ' . self::q($d['probka']['plik']) . ' ('
                . (int) ($d['probka']['n'] ?? 0) . ').</p>';
        }
        $h .= '<ul>';
        foreach (array_reverse($d['oceny'] ?? []) as $o) {
            $n = (int) ($o['ocenione'] ?? 0);
            $proc = $n ? intdiv(100 * (int) ($o['trafne'] ?? 0), $n) . '%' : '-';
            $h .= '<li>' . self::q(($o['data'] ?? '') . ' · ' . ($o['plik'] ?? '')
                . (($o['tryb'] ?? '') === 'teraz' ? ' (po zmianie)' : '')) . ': <b>'
                . self::q($proc) . '</b> <span class="m">z ' . $n . '</span></li>';
        }
        $h .= '</ul>';
        $this->wyslij_strone('Raport poczty', $h);
    }

    public function otworz()
    {
        $rc = rcube::get_instance();
        $id = rcube_utils::get_input_string('_id', rcube_utils::INPUT_GET);
        $cel = null;
        foreach (($this->dane()['sekcje'] ?? []) as $s) {
            foreach (($s['pozycje'] ?? []) as $p) {
                if (is_string($id) && $id !== '' && ($p['id'] ?? null) === $id) {
                    $cel = $p;
                    break 2;
                }
            }
        }
        $uid = null;
        // a plugin task does not open IMAP by itself; connect only on the message link
        if ($cel && !empty($cel['mbox']) && !empty($cel['msgid']) && $rc->storage_connect()) {
            $storage = $rc->get_storage();
            $wynik = $storage->search_once((string) $cel['mbox'],
                'HEADER MESSAGE-ID ' . rcube_imap_generic::escape((string) $cel['msgid']));
            $uids = $wynik ? $wynik->get() : [];
            $uid = $uids ? end($uids) : null;
        }
        if ($uid) {
            $rc->output->redirect(['_task' => 'mail', '_action' => 'show',
                '_mbox' => (string) $cel['mbox'], '_uid' => $uid]);
        }
        $rc->output->redirect(['_task' => 'raport', '_action' => 'index', '_blad' => 'brak']);
    }
}
