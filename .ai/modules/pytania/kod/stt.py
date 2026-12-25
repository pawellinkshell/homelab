"""Speech to text: Parakeet, with Canary for the transcripts that are not in Latin letters (HOM-1962).

Parakeet picks the language by itself (the image ignores --language for it), so a short Polish
command sometimes comes back in Cyrillic. Canary takes the language as an input, but turns silence
into words and is slower, so it only repeats those transcripts.

Runs inside the rhasspy/wyoming-whisper image in place of its docker_run.sh, same arguments.
"""
import logging
import runpy
import tempfile
import unicodedata
import wave

from wyoming_faster_whisper import sherpa_handler
from wyoming_faster_whisper.onnx_asr_handler import OnnxAsrTranscriber

ZAPAS = "nemo-canary-1b-v2"
JEZYK = "pl"
CISZA = 0.2  # seconds; measured: 0.5 gives more word errors than 0.2


def obce_litery(tekst):
    return any(z.isalpha() and not unicodedata.name(z, "").startswith("LATIN") for z in tekst)


def dodaj_cisze(wav_path, cel):
    """Copy the WAV with silence in front: sherpa-onnx 2 loses the start of a word that opens the recording."""
    with wave.open(str(wav_path), "rb") as we, wave.open(cel, "wb") as wy:
        wy.setparams(we.getparams())
        wy.writeframes(bytes(int(we.getframerate() * CISZA) * we.getsampwidth() * we.getnchannels()))
        wy.writeframes(we.readframes(we.getnframes()))


class Transkrypcja(sherpa_handler.SherpaTranscriber):
    def __init__(self, model_id, cache_dir, local_files_only=False, **reszta):
        super().__init__(model_id, cache_dir, local_files_only=local_files_only, **reszta)
        # Loaded at start, not on first use: a failure must show in the deploy, not in a command.
        self.zapas = OnnxAsrTranscriber(ZAPAS, cache_dir, local_files_only, quantization="int8")
        logging.getLogger(__name__).info("Fallback model loaded: %s", ZAPAS)

    def transcribe(self, wav_path, language, *args, **kwargs):
        with tempfile.NamedTemporaryFile(suffix=".wav") as z_cisza:
            dodaj_cisze(wav_path, z_cisza)
            tekst = super().transcribe(z_cisza.name, language, *args, **kwargs)
        if not obce_litery(tekst):
            return tekst
        logging.getLogger(__name__).info("Non-Latin transcript, repeating with %s", ZAPAS)
        return self.zapas.transcribe(wav_path, JEZYK)


if __name__ == "__main__":
    sherpa_handler.SherpaTranscriber = Transkrypcja  # models.py imports it when it loads the model
    runpy.run_module("wyoming_faster_whisper", run_name="__main__")
