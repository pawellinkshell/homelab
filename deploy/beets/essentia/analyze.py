"""Essentia audio analysis service (HOM-117), used by the beets plugin `analysis`.

GET /analyze?path=/music/...&length=<seconds>  ->  JSON
  {"styles": [["Electronic---House", 0.61], ...],   top 5 Discogs styles (sigmoid, 0..1)
   "mood": {"party": .., "happy": .., "sad": .., "relaxed": .., "aggressive": ..},
   "danceability": .., "voice": ..,                   probabilities 0..1
   "cutoff": <Hz>,                                    highest frequency with real content, see cutoff()
   "seconds": <analysed audio>, "took": <processing time>}
GET /health  ->  {"ok": true}

Only the middle WINDOW seconds are analysed (hour-long DJ sets stay cheap). Audio is decoded by ffmpeg to 16 kHz
mono, then Discogs-EffNet gives embeddings and the classification heads average over all patches.
One request at a time (plain HTTPServer): the beets plugin calls it track by track.
Not published outside the Docker network of the beets stack.
"""
import json
import os
import subprocess
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
from essentia.standard import TensorflowPredict2D, TensorflowPredictEffnetDiscogs

ROOT = "/music/"
MODELS = "/models"
SR = 16000
WINDOW = 360
HEADS = {  # name -> (model file, index of the positive class in its "classes")
    "party": ("mood_party", 1),
    "happy": ("mood_happy", 0),
    "sad": ("mood_sad", 1),
    "relaxed": ("mood_relaxed", 1),
    "aggressive": ("mood_aggressive", 0),
    "danceability": ("danceability", 0),
    "voice": ("voice_instrumental", 1),
}

effnet = TensorflowPredictEffnetDiscogs(graphFilename=f"{MODELS}/discogs-effnet-bs64-1.pb",
                                        output="PartitionedCall:1")
genre = TensorflowPredict2D(graphFilename=f"{MODELS}/genre_discogs400-discogs-effnet-1.pb",
                            input="serving_default_model_Placeholder", output="PartitionedCall:0")
with open(f"{MODELS}/genre_discogs400-discogs-effnet-1.json") as f:
    LABELS = json.load(f)["classes"]
heads = {name: (TensorflowPredict2D(graphFilename=f"{MODELS}/{model}-discogs-effnet-1.pb",
                                    input="model/Placeholder", output="model/Softmax"), idx)
         for name, (model, idx) in HEADS.items()}


def load(path, length):
    start = max(0.0, length / 2 - WINDOW / 2) if length > WINDOW else 0.0
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{start:.1f}", "-t", str(WINDOW), "-i", path,
           "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True, timeout=600).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def cutoff(path, length, seconds=30, rate=44100):
    """Highest frequency (Hz) whose level is 20 dB above the spectrum's floor, from 30 s in the middle.

    MP3 encoders cut everything above a bitrate-dependent frequency (about 16 kHz at 128 kbps, 19-20 kHz at
    192-320 kbps). A 320 kbps file that stops at 16 kHz was made from a 128 kbps one.
    """
    start = max(0.0, length / 2 - seconds / 2)
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{start:.1f}", "-t", str(seconds), "-i", path,
           "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"]
    x = np.frombuffer(subprocess.run(cmd, capture_output=True, check=True, timeout=300).stdout, dtype=np.float32)
    n = 4096
    frames = len(x) // n
    if frames < 10:
        return 0
    spec = np.abs(np.fft.rfft(x[: frames * n].reshape(frames, n) * np.hanning(n), axis=1)) ** 2
    db = 10 * np.log10(spec.mean(axis=0) + 1e-20)
    band = int(200 * n / rate)  # about 200 Hz per band
    bands = db[: len(db) // band * band].reshape(-1, band).mean(axis=1)
    floor = np.percentile(bands, 5)
    above = np.nonzero(bands > floor + 20)[0]
    return int((above[-1] + 1) * band * rate / n) if len(above) else 0


def analyze(path, length):
    t0 = time.time()
    audio = load(path, length)
    if len(audio) < 3 * SR:
        raise ValueError("too short")
    emb = effnet(audio)
    styles = genre(emb).mean(axis=0)
    top = np.argsort(styles)[::-1][:5]
    out = {"styles": [[LABELS[i], round(float(styles[i]), 3)] for i in top], "mood": {}}
    for name, (model, idx) in heads.items():
        p = round(float(model(emb).mean(axis=0)[idx]), 3)
        if name in ("danceability", "voice"):
            out[name] = p
        else:
            out["mood"][name] = p
    out["cutoff"] = cutoff(path, length)
    out["seconds"] = round(len(audio) / SR, 1)
    out["took"] = round(time.time() - t0, 1)
    return out


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if url.path == "/health":
            return self.reply(200, {"ok": True})
        if url.path != "/analyze":
            return self.reply(404, {"error": "not found"})
        q = urllib.parse.parse_qs(url.query)
        path = os.path.realpath(q.get("path", [""])[0])
        if not path.startswith(ROOT) or not os.path.isfile(path):
            return self.reply(400, {"error": "path must be a file under /music"})
        try:
            length = float(q.get("length", ["0"])[0])
            return self.reply(200, analyze(path, length))
        except (ValueError, RuntimeError, subprocess.SubprocessError) as e:
            return self.reply(422, {"error": str(e)[:300]})

    def log_message(self, fmt, *args):  # one short line per request, without the query string
        print(f"{self.command} {self.path.split('?')[0]} {args[1] if len(args) > 1 else ''}")


if __name__ == "__main__":
    print(f"essentia ready, {len(LABELS)} styles, heads: {', '.join(heads)}")
    HTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
