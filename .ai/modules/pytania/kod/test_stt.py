#!/usr/bin/env python3
"""Tests for stt.py (HOM-1962): python3 .ai/modules/pytania/kod/test_stt.py"""
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


class Parakeet:
    tekst = ""

    def __init__(self, model_id, cache_dir, local_files_only=False, **reszta):
        pass

    def transcribe(self, wav_path, language, beam_size=5, initial_prompt=None):
        return self.tekst


class Canary:
    def __init__(self, model_id, cache_dir, local_files_only, quantization=None):
        self.jezyki = []

    def transcribe(self, wav_path, language):
        self.jezyki.append(language)
        return "Włącz gniazdko ekspres."


# The image's package is not installed here: stand-ins with the same signatures.
pakiet = types.ModuleType("wyoming_faster_whisper")
pakiet.sherpa_handler = types.ModuleType("wyoming_faster_whisper.sherpa_handler")
pakiet.sherpa_handler.SherpaTranscriber = Parakeet
onnx = types.ModuleType("wyoming_faster_whisper.onnx_asr_handler")
onnx.OnnxAsrTranscriber = Canary
sys.modules.update({m.__name__: m for m in (pakiet, pakiet.sherpa_handler, onnx)})
import stt  # noqa: E402


class Transkrypcja(unittest.TestCase):
    def rozpoznaj(self, tekst):
        t = stt.Transkrypcja("parakeet", "/data", local_files_only=True, cpu_threads=4)
        t.tekst = tekst
        return t.transcribe("a.wav", "pl", beam_size=5, initial_prompt=None), t.zapas.jezyki

    def test_cyrylica_idzie_do_canary_po_polsku(self):
        for tekst in ("Влоч гнястко экспрес", "Чисто отwarте окна."):
            self.assertEqual(self.rozpoznaj(tekst), ("Włącz gniazdko ekspres.", ["pl"]))

    def test_tekst_lacinski_i_cisza_zostaja_z_parakeeta(self):
        for tekst in ("Zażółć gęślą jaźń, 50%!", ""):
            self.assertEqual(self.rozpoznaj(tekst), (tekst, []))


if __name__ == "__main__":
    unittest.main()
