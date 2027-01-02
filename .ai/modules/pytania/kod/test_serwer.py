#!/usr/bin/env python3
"""Tests for serwer.py (HOM-315). Stdlib only: python3 .ai/modules/pytania/kod/test_serwer.py"""
import functools
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
WIRING = os.path.join(HERE, "..", "..", "..", "domains", "_spiecie", "pytania")
sys.path.insert(0, WIRING)   # claude_koszty.py (HOM-2185)
sys.path.insert(0, HERE)
import serwer  # noqa: E402


class Koszty(unittest.TestCase):
    def test_cost_log_is_a_wiring_file(self):   # HOM-2185: app-deploy refuses a file named twice
        plik = "claude_koszty.py"
        with open(os.path.join(HERE, "manifest.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertTrue(os.path.isfile(os.path.join(WIRING, plik)))
        self.assertEqual(manifest["wiring_restart"], {plik: ["claude"]})
        self.assertNotIn(plik, [p["src"] for p in manifest["files"]])
        with open(os.path.join(HERE, "docker-compose.yml"), encoding="utf-8") as f:
            self.assertIn(f"- ./{plik}:/app/{plik}:ro", f.read())

    def test_cost_line_appended_beside_counter(self):
        # HOM-348
        with tempfile.TemporaryDirectory() as d:
            run = lambda argv, **kw: subprocess.CompletedProcess(argv, 0, json.dumps({"is_error": False, "result": "{}", "total_cost_usd": 0.02, "usage": {"input_tokens": 10, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 9999, "output_tokens": 5}, "modelUsage": {"claude-sonnet-5-5": {}}}), "")  # noqa: E731
            with mock.patch.object(serwer, "LICZNIK", os.path.join(d, "licznik.json")), \
                    mock.patch.object(serwer, "token", return_value="t"):
                serwer.wolaj("x", run=run)
            with open(os.path.join(d, "claude-koszty.jsonl")) as f:
                e = json.loads(f.read())
        self.assertEqual((e["service"], e["tokens"], e["total_cost_usd"]), ("pytania", 115, 0.02))

    def test_missing_cost_does_not_break_the_answer(self):   # HOM-2010
        for cost in ({"total_cost_usd": None}, {}):
            with tempfile.TemporaryDirectory() as d:
                out = json.dumps(dict({"is_error": False, "result": "{}", "usage": {"output_tokens": 5}}, **cost))
                with mock.patch.object(serwer, "LICZNIK", os.path.join(d, "licznik.json")), \
                        mock.patch.object(serwer, "token", return_value="t"):
                    serwer.wolaj("x", run=lambda argv, **kw: subprocess.CompletedProcess(argv, 0, out, ""))
                with open(os.path.join(d, "claude-koszty.jsonl")) as f:
                    e = json.loads(f.read())
            self.assertEqual((e["tokens"], e["total_cost_usd"]), (5, None))


class Licznik(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.plik = os.path.join(self.dir.name, "licznik.json")

    def tearDown(self):
        self.dir.cleanup()

    def test_counts_up_to_limit_then_refuses(self):
        wyniki = [serwer.zuzyj(self.plik, limit=3, dzien="2026-11-17") for _ in range(4)]
        self.assertEqual(wyniki, [(True, 1), (True, 2), (True, 3), (False, 4)])
        with open(self.plik) as f:
            self.assertEqual(json.load(f), {"dzien": "2026-11-17", "liczba": 3})

    def test_new_day_resets(self):
        serwer.zuzyj(self.plik, limit=1, dzien="2026-11-17")
        self.assertEqual(serwer.zuzyj(self.plik, limit=1, dzien="2026-11-17"), (False, 2))
        self.assertEqual(serwer.zuzyj(self.plik, limit=1, dzien="2026-11-18"), (True, 1))

    def test_broken_file_starts_at_zero(self):
        with open(self.plik, "w") as f:
            f.write("[nie json")
        self.assertEqual(serwer.zuzyj(self.plik, limit=30, dzien="2026-11-17"), (True, 1))

    def test_default_limit_is_30(self):
        self.assertEqual(serwer.LIMIT, 30)


class Zapytanie(unittest.TestCase):
    def test_last_user_question_only(self):
        self.assertEqual(serwer.zapytanie([{"role": "system", "content": "HA prompt"},
                                           {"role": "user", "content": " co to jest kumkwat? "}]),
                         "co to jest kumkwat?")

    def test_history_kept_short_and_labelled(self):
        msgs = [{"role": "user", "content": f"p{i}"} if i % 2 == 0 else
                {"role": "assistant", "content": f"o{i}"} for i in range(10)]
        msgs.append({"role": "user", "content": "ostatnie"})
        t = serwer.zapytanie(msgs)
        self.assertTrue(t.endswith("Pytanie: ostatnie"))
        self.assertNotIn("p0", t)
        self.assertIn("Asystent: o9", t)
        self.assertEqual(t.count("\n"), serwer.HISTORIA + 2)

    def test_no_user_question(self):
        self.assertIsNone(serwer.zapytanie([{"role": "system", "content": "x"}]))
        self.assertIsNone(serwer.zapytanie([{"role": "user", "content": "a"},
                                            {"role": "assistant", "content": "b"}]))
        self.assertIsNone(serwer.zapytanie([{"role": "user", "content": "  "}]))

    def test_tool_messages_dropped(self):
        t = serwer.zapytanie([{"role": "tool", "content": "sekret"}, {"role": "user", "content": "ile?"}])
        self.assertEqual(t, "ile?")


class DoCzytania(unittest.TestCase):
    def test_strips_markdown(self):
        self.assertEqual(serwer.do_czytania("**Kumkwat** to _owoc_.\n- mały\n- [link](http://x)"),
                         "Kumkwat to owoc. mały link")

    def test_long_answer_cut_at_sentence(self):
        t = serwer.do_czytania("Zdanie pierwsze. " * 100)
        self.assertLessEqual(len(t), serwer.MAKS_ODPOWIEDZ)
        self.assertTrue(t.endswith("."))


class Claude(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.tok = os.path.join(self.dir.name, "claude")
        with open(self.tok, "w") as f:
            f.write("sk-ant-oat01-test\n")
        p = mock.patch.object(serwer, "TOKEN_PLIK", self.tok)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.dir.cleanup)

    def run_ok(self, *a, **kw):
        self.kw = kw
        self.args = a[0]
        return subprocess.CompletedProcess(a[0], 0, json.dumps({"result": "Około trzech godzin."}), "")

    def test_no_tools_token_only_question_on_stdin(self):
        self.assertEqual(serwer.wolaj("ile trwa lot?", run=self.run_ok), "Około trzech godzin.")
        i = self.args.index("--tools")
        self.assertEqual(self.args[i + 1], "")
        self.assertIn("--strict-mcp-config", self.args)
        self.assertNotIn("ile trwa lot?", " ".join(self.args))
        self.assertEqual(self.kw["input"], "ile trwa lot?")
        self.assertEqual(set(self.kw["env"]), {"PATH", "HOME", "CLAUDE_CODE_OAUTH_TOKEN", "DISABLE_AUTOUPDATER",
                                               "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"})
        self.assertEqual(self.kw["env"]["CLAUDE_CODE_OAUTH_TOKEN"], "sk-ant-oat01-test")

    def test_error_result_raises(self):
        def run(*a, **kw):
            return subprocess.CompletedProcess(a[0], 1, json.dumps({"is_error": True, "result": "limit"}), "")
        with self.assertRaises(serwer.ClaudeError):
            serwer.wolaj("x", run=run)

    def test_missing_token(self):
        with self.assertRaises(serwer.ClaudeError):
            serwer.token(os.path.join(self.dir.name, "brak"))


class Odpowiedz(unittest.TestCase):
    Q = [{"role": "user", "content": "co to jest kumkwat"}]

    def test_over_limit_does_not_call_claude(self):
        wolaj = mock.Mock()
        self.assertEqual(serwer.odpowiedz(self.Q, wolaj_=wolaj, zuzyj_=lambda: (False, 31)),
                         serwer.LIMIT_TEKST)
        wolaj.assert_not_called()

    def test_answer(self):
        t = serwer.odpowiedz(self.Q, wolaj_=lambda q: "Mały **cytrus**.", zuzyj_=lambda: (True, 1))
        self.assertEqual(t, "Mały cytrus.")

    def test_timeout_and_error(self):
        def timeout(q):
            raise subprocess.TimeoutExpired("claude", 1)

        def blad(q):
            raise serwer.ClaudeError("401")
        self.assertEqual(serwer.odpowiedz(self.Q, wolaj_=timeout, zuzyj_=lambda: (True, 1)), serwer.CZAS_TEKST)
        self.assertEqual(serwer.odpowiedz(self.Q, wolaj_=blad, zuzyj_=lambda: (True, 1)), serwer.BLAD_TEKST)

    def test_no_question_uses_no_quota(self):
        zuzyj = mock.Mock()
        serwer.odpowiedz([], zuzyj_=zuzyj)
        zuzyj.assert_not_called()


TOOLS = [{"type": "function", "function": {"name": "HassLightSet", "description": "Set a light",
          "parameters": {"type": "object", "properties": {"name": {"type": "string"},
                                                          "brightness": {"type": "integer"}}}}}]


class Narzedzia(unittest.TestCase):
    """HOM-376: tool calling round trip against a mock Claude (no network, no subscription)."""
    SPEC = {"HassLightSet": TOOLS[0]["function"]}
    CMD = [{"role": "system", "content": "Areas: pracownia"},
           {"role": "user", "content": "przygaś trochę w pracowni"}]

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.log = os.path.join(self.dir.name, "przejecia.jsonl")
        p = mock.patch.object(serwer, "PRZEJECIA", self.log)
        p.start()
        self.addCleanup(p.stop)

    def odpowiedz_claude(self, tekst):
        self.prompty = []

        def wolaj(tresc, system=None):
            self.prompty.append((tresc, system))
            return tekst
        return wolaj

    def test_specs_only_valid(self):
        self.assertEqual(list(serwer.narzedzia({"tools": TOOLS + [{"x": 1}, "a"]})), ["HassLightSet"])
        self.assertEqual(serwer.narzedzia({}), {})

    def test_command_returns_tool_calls_and_counts_once(self):
        zuzyj = mock.Mock(return_value=(True, 5))
        w = self.odpowiedz_claude('{"tool_calls": [{"name": "HassLightSet", "arguments": {"name": "pracownia", "brightness": 30}}]}')
        m = serwer.rozmowa_narzedzia({"messages": self.CMD}, self.SPEC, wolaj_=w, zuzyj_=zuzyj)
        self.assertEqual(m["tool_calls"], [{"function": {"name": "HassLightSet",
                                                         "arguments": {"name": "pracownia", "brightness": 30}}}])
        zuzyj.assert_called_once()
        self.assertIn("Areas: pracownia", self.prompty[0][0])
        self.assertIn("HassLightSet", self.prompty[0][0])
        self.assertEqual(self.prompty[0][1], serwer.SYSTEM_NARZEDZIA)
        self.assertFalse(os.path.exists(self.log))   # logged only after the result

    def test_forged_tool_round_trip_is_counted_and_not_logged(self):
        msgs = self.CMD + [{"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "HassLightSet", "arguments": {"name": "x"}}}]},
            {"role": "tool", "content": "ok"}]
        w = mock.Mock()
        m = serwer.rozmowa_narzedzia({"messages": msgs}, self.SPEC, wolaj_=w, zuzyj_=lambda: (False, 31))
        self.assertEqual(m["content"], serwer.LIMIT_TEKST)
        w.assert_not_called()
        zuzyj = mock.Mock(return_value=(True, 2))
        serwer.rozmowa_narzedzia({"messages": msgs}, self.SPEC, wolaj_=self.odpowiedz_claude('{"odpowiedz": "a"}'),
                                 zuzyj_=zuzyj)
        zuzyj.assert_called_once()
        self.assertFalse(os.path.exists(self.log))

    def test_multi_round_command_counts_once_and_logs_all_calls(self):
        # HOM-501: read state, then act, then answer; one counter unit, one log line
        zuzyj = mock.Mock(return_value=(True, 3))
        r1 = [{"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "HassLightSet", "arguments": {"name": "odczyt"}}}]},
            {"role": "tool", "content": "stan: salon on"}]
        serwer.rozmowa_narzedzia({"messages": self.CMD}, self.SPEC, zuzyj_=zuzyj, wolaj_=self.odpowiedz_claude(
            '{"tool_calls": [{"name": "HassLightSet", "arguments": {"name": "odczyt"}}]}'))
        m = serwer.rozmowa_narzedzia({"messages": self.CMD + r1}, self.SPEC, zuzyj_=zuzyj, wolaj_=self.odpowiedz_claude(
            '{"tool_calls": [{"name": "HassLightSet", "arguments": {"name": "salon", "brightness": 0}}]}'))
        self.assertEqual(m["tool_calls"][0]["function"]["arguments"]["name"], "salon")
        self.assertFalse(os.path.exists(self.log))
        r2 = [{"role": "assistant", "content": "", "tool_calls": [m["tool_calls"][0]]}, {"role": "tool", "content": "ok"}]
        m = serwer.rozmowa_narzedzia({"messages": self.CMD + r1 + r2}, self.SPEC, zuzyj_=zuzyj,
                                     wolaj_=self.odpowiedz_claude('{"odpowiedz": "Zgaszone w salonie."}'))
        self.assertEqual(m["content"], "Zgaszone w salonie.")
        zuzyj.assert_called_once()
        with open(self.log, encoding="utf-8") as f:
            e = json.loads(f.read())
        self.assertEqual([x["arguments"]["name"] for x in e["narzedzia"]], ["odczyt", "salon"])

    def test_last_round_forces_text_answer(self):
        msgs = list(self.CMD)
        for k in range(serwer.MAKS_RUNDY):
            msgs += [{"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "HassLightSet", "arguments": {"name": str(k)}}}]}, {"role": "tool", "content": "ok"}]
        serwer.wydaj(serwer.klucz_rozmowy(msgs))
        m = serwer.rozmowa_narzedzia({"messages": msgs}, self.SPEC, zuzyj_=mock.Mock(),
                                     wolaj_=self.odpowiedz_claude('{"tool_calls": [{"name": "HassLightSet", "arguments": {}}]}'))
        self.assertNotIn("tool_calls", m)
        self.assertIn(serwer.OSTATNIA_RUNDA, self.prompty[0][0])

    def test_confirmation_is_free_once_and_expires(self):
        k = serwer.klucz_wywolan("cmd", [("HassLightSet", {"a": 1})])
        serwer.wydaj(k, teraz_=100)
        self.assertTrue(serwer.odbierz(k, teraz_=101))
        self.assertFalse(serwer.odbierz(k, teraz_=102))
        serwer.wydaj(k, teraz_=100)
        self.assertFalse(serwer.odbierz(k, teraz_=100 + serwer.WAZNOSC + 1))

    def test_round_trip_logs_takeover_and_is_not_counted(self):
        msgs = self.CMD + [{"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "HassLightSet", "arguments": {"name": "pracownia", "brightness": 30}}}]},
            {"role": "tool", "content": '{"success": true}'}]
        zuzyj = mock.Mock()
        serwer.wydaj(serwer.klucz_rozmowy(msgs))
        w = self.odpowiedz_claude('{"tool_calls": [{"name": "HassLightSet", "arguments": {}}], "odpowiedz": "Przygaszone."}')
        m = serwer.rozmowa_narzedzia({"messages": msgs}, self.SPEC, wolaj_=w, zuzyj_=zuzyj)
        zuzyj.assert_not_called()
        self.assertEqual(m, {"role": "assistant", "content": "Przygaszone."})   # no second tool loop
        self.assertIn('Narzędzie: {"success": true}', self.prompty[0][0])
        with open(self.log, encoding="utf-8") as f:
            e = json.loads(f.read())
        self.assertEqual(e["polecenie"], "przygaś trochę w pracowni")
        self.assertEqual(e["narzedzia"], [{"name": "HassLightSet", "wynik": '{"success": true}',
                                           "arguments": {"name": "pracownia", "brightness": 30}}])

    def test_plain_question_with_tools_is_not_logged(self):
        w = self.odpowiedz_claude('{"odpowiedz": "Mały cytrus."}')
        m = serwer.rozmowa_narzedzia({"messages": [{"role": "user", "content": "co to kumkwat"}]},
                                     self.SPEC, wolaj_=w, zuzyj_=lambda: (True, 1))
        self.assertEqual(m, {"role": "assistant", "content": "Mały cytrus."})
        self.assertFalse(os.path.exists(self.log))

    def test_unknown_tool_dropped_and_non_json_is_text(self):
        self.assertEqual(serwer.rozbierz('{"tool_calls": [{"name": "Rm", "arguments": {}}]}', self.SPEC), ([], ""))
        self.assertEqual(serwer.rozbierz("Zwykły tekst.", self.SPEC), ([], "Zwykły tekst."))
        self.assertEqual(serwer.rozbierz('```json\n{"odpowiedz": "ok"}\n```', self.SPEC), ([], "ok"))
        self.assertEqual(serwer.rozbierz('{"tool_calls": [{"name": "HassLightSet", "arguments": "{\\"name\\": \\"a\\"}"}]}',
                                         self.SPEC), ([("HassLightSet", {"name": "a"})], ""))

    def test_over_limit_no_claude(self):
        w = mock.Mock()
        m = serwer.rozmowa_narzedzia({"messages": self.CMD}, self.SPEC, wolaj_=w, zuzyj_=lambda: (False, 31))
        self.assertEqual(m["content"], serwer.LIMIT_TEKST)
        w.assert_not_called()

    def test_claude_error(self):
        def blad(t, s=None):
            raise serwer.ClaudeError("x")
        m = serwer.rozmowa_narzedzia({"messages": self.CMD}, self.SPEC, wolaj_=blad, zuzyj_=lambda: (True, 1))
        self.assertEqual(m["content"], serwer.BLAD_TEKST)

    def test_system_prompt_flag(self):
        self.assertIn(serwer.SYSTEM_NARZEDZIA, serwer.polecenie(system=serwer.SYSTEM_NARZEDZIA))
        self.assertIn(serwer.SYSTEM, serwer.polecenie())


class BarwaPoZmianie(unittest.TestCase):
    """HOM-1262: „Barwa <pokój>” refreshes up to ~7 s after a colour change; a read before that
    reports a false failure."""
    SET = ("light__HassLightSet", {"name": "salon", "temperature": 2700})
    READ = ("homeassistant__GetLiveContext", {})
    SPEC = {n: {"name": n} for n in (SET[0], READ[0])}
    CMD = [{"role": "user", "content": "ustaw w salonie ciepłe światło"}]

    @staticmethod
    def runda(*w):
        return [{"role": "assistant", "content": "",
                 "tool_calls": [{"function": {"name": n, "arguments": a}} for n, a in w]},
                {"role": "tool", "content": "ok"}]

    def krok(self, msgs, *w):
        czekaj = mock.Mock()
        odp = json.dumps({"tool_calls": [{"name": n, "arguments": a} for n, a in w]})
        m = serwer.rozmowa_narzedzia({"messages": msgs}, self.SPEC, wolaj_=lambda t, s=None: odp,
                                     zuzyj_=lambda: (True, 1), czekaj_=czekaj)
        return [c["function"]["name"] for c in m["tool_calls"]], czekaj

    def test_read_batched_with_colour_set_is_left_for_the_next_round(self):
        nazwy, czekaj = self.krok(self.CMD, self.SET, self.READ)
        self.assertEqual(nazwy, [self.SET[0]])
        czekaj.assert_not_called()
        # the confirmation of what was really issued stays free
        self.assertTrue(serwer.odbierz(serwer.klucz_rozmowy(self.CMD + self.runda(self.SET))))

    def test_read_before_the_set_stays_in_the_batch(self):
        nazwy, _ = self.krok(self.CMD, self.READ, self.SET)
        self.assertEqual(nazwy, [self.READ[0], self.SET[0]])

    def test_read_after_colour_set_waits_for_the_sensor(self):
        msgs = self.CMD + self.runda(self.SET)
        serwer.wydaj(serwer.klucz_rozmowy(msgs))
        nazwy, czekaj = self.krok(msgs, self.READ)
        self.assertEqual(nazwy, [self.READ[0]])
        czekaj.assert_called_once_with(serwer.ODSWIEZANIE)

    def test_brightness_only_is_neither_split_nor_delayed(self):
        jasnosc = (self.SET[0], {"name": "salon", "brightness": 30})
        nazwy, _ = self.krok(self.CMD, jasnosc, self.READ)
        self.assertEqual(nazwy, [jasnosc[0], self.READ[0]])
        msgs = self.CMD + self.runda(jasnosc)
        serwer.wydaj(serwer.klucz_rozmowy(msgs))
        _, czekaj = self.krok(msgs, self.READ)
        czekaj.assert_not_called()

    def odczyt(self, zmiana, argumenty):
        """Arguments of the read issued after `zmiana`; its confirmation must stay free."""
        msgs = self.CMD + self.runda(zmiana)
        serwer.wydaj(serwer.klucz_rozmowy(msgs))
        odp = json.dumps({"tool_calls": [{"name": self.READ[0], "arguments": argumenty}]})
        m = serwer.rozmowa_narzedzia({"messages": msgs}, self.SPEC, wolaj_=lambda t, s=None: odp,
                                     zuzyj_=lambda: (True, 1), czekaj_=mock.Mock())
        wydane = m["tool_calls"][0]["function"]["arguments"]
        self.assertTrue(serwer.odbierz(serwer.klucz_rozmowy(
            msgs + self.runda((self.READ[0], wydane)))))
        return wydane

    def test_read_of_the_lamp_after_colour_set_also_reads_the_sensor(self):
        # HOM-1464: domain „light” never returns „Barwa <pokój>”
        self.assertEqual(self.odczyt(self.SET, {"domain": "light", "area": "Salon"}), {"area": "Salon"})
        self.assertEqual(self.odczyt(self.SET, {"name": "Światło salon"}), {})

    def test_sensor_read_and_brightness_check_are_left_alone(self):
        for nazwa in ("Barwa salon", "barwa salon"):   # HA matches names case-insensitively
            czujnik = {"name": nazwa, "domain": "sensor"}
            self.assertEqual(self.odczyt(self.SET, czujnik), czujnik)
        lampa = {"domain": "light", "area": "Salon"}
        self.assertEqual(self.odczyt((self.SET[0], {"name": "salon", "brightness": 30}), lampa), lampa)


class OdczytPoWlaczeniu(unittest.TestCase):
    """HOM-1589 A1: Hue lamps behind a relay join ~5–6 s after HassTurnOn; a read before that
    reports brightness 0."""
    ON = ("intent__HassTurnOn", {"area": "sypialnia", "domain": ["light"]})
    GNIAZDKO = ("intent__HassTurnOn", {"name": "Gniazdko ładowarki"})
    READ = BarwaPoZmianie.READ
    SPEC = {n: {"name": n} for n in (ON[0], READ[0])}
    CMD = [{"role": "user", "content": "włącz światło w sypialni i sprawdź barwę"}]
    runda = staticmethod(BarwaPoZmianie.runda)
    krok = BarwaPoZmianie.krok

    def po(self, *rundy):
        msgs = self.CMD + [m for r in rundy for m in self.runda(r)]
        serwer.wydaj(serwer.klucz_rozmowy(msgs))
        return self.krok(msgs, self.READ)[1]

    def test_read_is_delayed_only_after_a_light_turn_on(self):
        self.po(self.ON).assert_called_once_with(serwer.ODSWIEZANIE)
        self.po(("intent__HassTurnOn", {"domain": "light"})).assert_called_once_with(serwer.ODSWIEZANIE)
        self.po(self.GNIAZDKO).assert_not_called()
        self.po(("intent__HassTurnOff", self.ON[1])).assert_not_called()
        self.po(self.ON, self.READ).assert_not_called()   # already waited once

    def test_read_batched_with_turn_on_is_left_for_the_next_round(self):
        nazwy, czekaj = self.krok(self.CMD, self.ON, self.READ)
        self.assertEqual(nazwy, [self.ON[0]])
        czekaj.assert_not_called()

    def test_read_is_delayed_when_ha_says_a_lamp_was_turned_on(self):
        # A2 failed 14.12: Claude turned the light on by name only, HA's result names the lamp
        call = ("intent__HassTurnOn", {"name": "Światło sypialnia"})
        for entity, waits in (("light.swiatlo_sypialnia", 1), ("switch.gniazdko", 0)):
            msgs = self.CMD + self.runda(call)
            msgs[-1]["content"] = json.dumps({"data": {"data": {"success": [{"type": "entity", "id": entity}]}}},
                                             separators=(",", ":"))
            serwer.wydaj(serwer.klucz_rozmowy(msgs))
            self.assertEqual(self.krok(msgs, self.READ)[1].call_count, waits, entity)

    def test_read_batched_with_a_turn_on_by_name_is_left_for_the_next_round(self):
        call = ("intent__HassTurnOn", {"name": "Światło sypialnia"})
        self.assertEqual(self.krok(self.CMD, call, self.READ)[0], [call[0]])


class WynikNarzedzia(unittest.TestCase):
    # HOM-500: a long GetLiveContext result reaches Claude whole, area aliases trimmed
    def kontekst(self, n):
        return "Live Context: An overview of the areas and the devices in this smart home:\n" + "".join(
            f"- names: Urządzenie {i}\n  domain: switch\n  state: 'off'\n"
            f"  areas: Hall, Korytarz, Przedpokój, korytarzu, przedpokoju\n" for i in range(n))

    def test_long_live_context_kept_whole(self):
        m = {"role": "tool", "content": json.dumps({"data": {"result": self.kontekst(150)}})}
        t = serwer.wynik_narzedzia(m)
        self.assertIn("Urządzenie 149\n", t)
        self.assertNotIn("Korytarz", t)
        self.assertIn("  areas: Hall\n", t)
        self.assertNotIn("obcięty", t)

    def test_other_json_result_kept_as_is(self):
        c = json.dumps({"data": {"response_type": "action_done", "success": []}})
        self.assertEqual(serwer.wynik_narzedzia({"role": "tool", "content": c}), c)

    def test_oversized_result_cut_with_note(self):
        with mock.patch.object(serwer, "MAKS_NARZEDZIE", 100), mock.patch.object(serwer, "log"):
            t = serwer.wynik_narzedzia({"role": "tool", "content": "x" * 500})
        self.assertTrue(t.endswith("[…wynik obcięty]"))

    def test_prompt_carries_whole_tool_result(self):
        spec = {"homeassistant__GetLiveContext": {"name": "homeassistant__GetLiveContext"}}
        w = [{"role": "user", "content": "Jakie urządzenia są wyłączone?"},
             {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "homeassistant__GetLiveContext", "arguments": {}}}]},
             {"role": "tool", "content": json.dumps({"data": {"result": self.kontekst(150)}})}]
        self.assertIn("Urządzenie 149", serwer.zapytanie_narzedzia(w, spec))


class Zestaw(unittest.TestCase):
    # HOM-501: the replay harness drives the tool loop against the simulated home, no Claude
    def test_scripted_two_round_case_passes(self):
        import zestaw
        with open(zestaw.PLIK, encoding="utf-8") as f:
            z = json.load(f)
        odp = iter(['{"tool_calls": [{"name": "GetLiveContext", "arguments": {}}]}',
                    '{"tool_calls": [{"name": "HassTurnOn", "arguments": {"area": "balkon", "domain": ["light"]}}]}',
                    '{"odpowiedz": "Włączyłem światło na balkonie."}'])
        p = {"pytanie": "Jeśli zimno na balkonie, zapal tam.", "stan": {"light.swiatlo_balkon": "on"}, "zawiera": ["balkon"]}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(serwer, "PRZEJECIA", os.path.join(d, "p")), \
                mock.patch.object(serwer, "log"):
            w = zestaw.przypadek(p, z["dom"], lambda tresc, system=None: next(odp))
        self.assertTrue(w["ok"], w["bledy"])
        self.assertEqual(w["rundy"], 2)

    def test_unknown_name_is_a_match_error(self):
        import zestaw
        d = zestaw.Dom([{"id": "switch.a", "nazwa": "Gniazdo A", "obszar": "x", "domena": "switch", "stan": "off"}])
        self.assertIn("error", d.wykonaj("HassTurnOn", {"name": "ekspres"}))
        d.wykonaj("HassTurnOn", {"name": "gniazdo a"})
        self.assertEqual(d.stan("switch.a"), "on")


class Atrapa(unittest.TestCase):
    """Real HTTP + real subprocess: a fake `claude` script stands in for Claude Code."""

    def test_full_round_trip_over_http(self):
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "claude")
            with open(fake, "w", encoding="utf-8") as f:
                f.write("#!/usr/bin/env python3\nimport json, sys\n"
                        "t = sys.stdin.buffer.read()\n"  # bytes: the server's stdin encoding follows the locale
                        "import re\nif re.search(rb'Narz.{1,2}dzie:', t):\n    r = {'odpowiedz': 'Gotowe.'}\n"
                        "else:\n    r = {'tool_calls': [{'name': 'HassLightSet', 'arguments': {'name': 'pracownia', 'brightness': 30}}]}\n"
                        "print(json.dumps({'result': json.dumps(r), 'is_error': False}))\n")
            os.chmod(fake, 0o755)
            if sys.platform == "win32":  # no shebangs on Windows: a .cmd launcher runs the script
                with open(fake + ".cmd", "w") as f:
                    f.write(f'@"{sys.executable}" "{fake}" %*\n')
                fake += ".cmd"
            tok = os.path.join(d, "tok")
            with open(tok, "w") as f:
                f.write("t")
            patches = [mock.patch.object(serwer, "CLAUDE", fake), mock.patch.object(serwer, "TOKEN_PLIK", tok),
                       mock.patch.object(serwer, "LICZNIK", os.path.join(d, "licznik.json")),
                       mock.patch.object(serwer, "zuzyj", functools.partial(serwer.zuzyj, os.path.join(d, "licznik.json"))),
                       mock.patch.object(serwer, "PRZEJECIA", os.path.join(d, "przejecia.jsonl"))]
            for p in patches:
                p.start()
            srv = serwer.http.server.ThreadingHTTPServer(("127.0.0.1", 0), serwer.Obsluga)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                def post(msgs):
                    req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/api/chat",
                                                 json.dumps({"model": "claude:latest", "messages": msgs, "tools": TOOLS,
                                                             "stream": False}).encode(),
                                                 {"Content-Type": "application/json"})
                    with urllib.request.urlopen(req, timeout=20) as r:
                        return json.loads(r.read())
                cmd = [{"role": "user", "content": "przygaś trochę w pracowni"}]
                m1 = post(cmd)["message"]
                self.assertEqual(m1["tool_calls"][0]["function"]["name"], "HassLightSet")
                m2 = post(cmd + [m1, {"role": "tool", "content": "ok"}])["message"]
                self.assertEqual(m2["content"], "Gotowe.")
                with open(os.path.join(d, "licznik.json")) as f:
                    self.assertEqual(json.load(f)["liczba"], 1)
                with open(os.path.join(d, "przejecia.jsonl")) as f:
                    self.assertEqual(len(f.readlines()), 1)
            finally:
                srv.shutdown()
                srv.server_close()
                for p in patches:
                    p.stop()


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = serwer.http.server.ThreadingHTTPServer(("127.0.0.1", 0), serwer.Obsluga)
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def get(self, path):
        with urllib.request.urlopen(self.url + path, timeout=5) as r:
            return r.status, r.read()

    def post(self, path, obj):
        req = urllib.request.Request(self.url + path, json.dumps(obj).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.headers.get("Content-Type"), r.read()

    def test_root_and_tags(self):
        self.assertEqual(self.get("/"), (200, b"Ollama is running"))
        _, body = self.get("/api/tags")
        self.assertEqual(json.loads(body)["models"][0]["model"], "claude:latest")

    def test_unknown_path_404(self):
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.get("/api/pull")
        self.assertEqual(e.exception.code, 404)

    def test_chat_stream(self):
        with mock.patch.object(serwer, "odpowiedz", return_value="Odpowiedź."):
            status, ctype, body = self.post("/api/chat", {"model": "claude:latest",
                                                          "messages": [{"role": "user", "content": "?"}]})
        linie = [json.loads(x) for x in body.splitlines()]
        self.assertEqual(ctype, "application/x-ndjson")
        self.assertEqual(linie[0]["message"], {"role": "assistant", "content": "Odpowiedź."})
        self.assertFalse(linie[0]["done"])
        self.assertTrue(linie[-1]["done"])
        self.assertEqual(linie[-1]["done_reason"], "stop")

    def test_chat_no_stream(self):
        with mock.patch.object(serwer, "odpowiedz", return_value="Tak."):
            _, ctype, body = self.post("/api/chat", {"messages": [{"role": "user", "content": "?"}],
                                                     "stream": False})
        d = json.loads(body)
        self.assertTrue(d["done"])
        self.assertEqual(d["message"]["content"], "Tak.")

    def test_empty_chat_loads_without_quota(self):
        with mock.patch.object(serwer, "odpowiedz") as o:
            _, _, body = self.post("/api/chat", {"model": "claude:latest", "messages": []})
        o.assert_not_called()
        self.assertTrue(json.loads(body)["done"])

    def test_bad_json_400(self):
        req = urllib.request.Request(self.url + "/api/chat", b"{nie", {"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(e.exception.code, 400)



class SummaryTest(unittest.TestCase):
    """The published summary.json (HOM-1996)."""
    NOW = 1798000000

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.counter = os.path.join(self.dir, "licznik.json")
        self.pub = os.path.join(self.dir, "pub")
        os.mkdir(self.pub)
        self.token = os.path.join(self.dir, "claude")
        with open(self.token, "w") as f:
            f.write("t")
        p = mock.patch.multiple(serwer, LICZNIK=self.counter, PRZEJECIA=os.path.join(self.dir, "p.jsonl"),
                                TOKEN_PLIK=self.token, PUB_DIR=self.pub, _last_call=None)
        p.start()
        self.addCleanup(p.stop)

    def published(self):
        serwer.publish(lambda: self.NOW)
        with open(os.path.join(self.pub, "summary.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_only_allowed_fields_pass(self):
        """A1: no question, answer, command, tool, argument or error text gets out, however a call ends."""
        leak = "SEKRET"
        tools = {"tools": [{"function": {"name": leak + "Tool", "parameters": {}}}],
                 "messages": [{"role": "user", "content": leak}]}
        call = json.dumps({"tool_calls": [{"name": leak + "Tool", "arguments": {"name": leak}}]})

        def done(**res):
            return lambda argv, **kw: subprocess.CompletedProcess(argv, 0, json.dumps(res), leak)

        def late(argv, **kw):
            raise subprocess.TimeoutExpired([leak], 40, output=leak)

        for run, want in ((done(result=leak), "OK "), (done(result=call), "OK "),
                          (done(is_error=True, result=leak), "⚠️ błąd "),
                          (lambda argv, **kw: subprocess.CompletedProcess(argv, 1, leak, leak), "⚠️ błąd "),
                          (late, "⚠️ przekroczony czas ")):
            ask = functools.partial(serwer.wolaj, run=run)
            for talk in (lambda: serwer.odpowiedz(tools["messages"], wolaj_=ask, zuzyj_=lambda: (True, 1)),
                         lambda: serwer.rozmowa_narzedzia(tools, serwer.narzedzia(tools), wolaj_=ask,
                                                          zuzyj_=lambda: (True, 1))):
                with mock.patch.object(serwer, "_last_call", None), mock.patch.object(serwer, "log"):
                    talk()
                    got = self.published()
                self.assertEqual(set(got), {"schema", "pairs", "generated_at"})
                self.assertNotIn(leak, json.dumps(got))
                self.assertEqual([name for name, _ in got["pairs"]], ["Ostatnie wywołanie", "Limit na dziś"])
                self.assertRegex(got["pairs"][0][1], "^" + want + r"\d\d\.\d\d \d\d:\d\d$")

    def test_counter_is_read_not_spent(self):
        def limit():
            return dict(self.published()["pairs"])["Limit na dziś"]
        self.assertEqual(limit(), f"0 z {serwer.LIMIT}")
        for state, want in (({"dzien": serwer.dzis(), "liczba": 5}, f"5 z {serwer.LIMIT}"),
                            ({"dzien": "2026-01-01", "liczba": 5}, f"0 z {serwer.LIMIT}"),
                            ({"dzien": serwer.dzis(), "liczba": serwer.LIMIT},
                             f"⚠️ wyczerpany, {serwer.LIMIT} z {serwer.LIMIT}"),
                            ({"dzien": serwer.dzis(), "liczba": "SEKRET"}, f"0 z {serwer.LIMIT}")):
            with open(self.counter, "w") as f:
                json.dump(state, f)
            self.assertEqual((limit(), limit()), (want, want))
            with open(self.counter) as f:
                self.assertEqual(json.load(f), state)

    def test_missing_or_empty_token_is_an_error(self):
        self.assertNotIn("error", self.published())
        open(self.token, "w").close()
        self.assertEqual(self.published()["error"], "brak tokenu Claude")
        os.remove(self.token)
        self.assertEqual(self.published()["error"], "brak tokenu Claude")

    def test_publish_replaces_the_file_and_never_raises(self):
        self.assertEqual(self.published()["pairs"][0][1], "bez pytań od startu serwera")
        self.assertEqual(os.listdir(self.pub), ["summary.json"])
        with mock.patch.object(serwer, "log") as log:
            with mock.patch.object(serwer, "summary", side_effect=TypeError("SEKRET")):
                serwer.publish()
            with mock.patch.object(serwer, "PUB_DIR", os.path.join(self.dir, "none")):
                serwer.publish()
        self.assertEqual(log.call_count, 2)
        self.assertNotIn("SEKRET", str(log.call_args_list))
        self.assertEqual(self.published()["schema"], 1)

    def test_sample_has_the_same_shape(self):
        with open(os.path.join(HERE, "summary.sample.json"), encoding="utf-8") as f:
            sample = json.load(f)
        got = self.published()
        self.assertEqual(set(sample), set(got))
        self.assertEqual([name for name, _ in sample["pairs"]], [name for name, _ in got["pairs"]])
        for text in [text for pair in got["pairs"] for text in pair]:
            self.assertLessEqual(len(text), 120)

    def test_only_the_server_mounts_its_own_folder(self):
        with open(os.path.join(HERE, "docker-compose.yml"), encoding="utf-8") as f:
            compose = f.read()
        self.assertEqual(compose.count("source: /opt/pub/pytania\n"), 1)
        self.assertEqual(compose.count("/opt/pub"), 1)


if __name__ == "__main__":
    unittest.main()
