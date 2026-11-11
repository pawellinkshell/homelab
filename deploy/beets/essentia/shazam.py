"""Audio recognition with Shazam (HOM-127), used by analyze.py for GET /identify.

shazamio is an unofficial client of Shazam's API: no key, but a hard rate limit (HTTP 429 after about a dozen
requests a minute). So: GAP seconds between requests, one wait of RATE_WAIT seconds after a 429, and after a
second 429 the remaining fragments are returned as errors. The caller (beets plugin `identify`) treats an error
as "not checked" and asks again in the next run, never as "unknown track".

identify(path, offsets) -> one dict per offset (seconds from the start of the file):
  {"at": 90.0, "artist": "Piersi", "title": "Bałkanica", "key": "92575810"}   a match (key: Shazam track id)
  {"at": 90.0}                                                                   no match
  {"at": 90.0, "error": "RateLimited: ..."}                                      not checked
"""
import asyncio
import os
import subprocess
import tempfile

SECONDS = 12  # length of one fragment; Shazam's own app listens for about this long
GAP = float(os.environ.get("SHAZAM_GAP", "6"))
RATE_WAIT = float(os.environ.get("SHAZAM_RATE_WAIT", "90"))
TIMEOUT = 40  # seconds for one request
MAX_OFFSETS = 60


def fragment(path, at, seconds=SECONDS):
    """WAV bytes (16 kHz mono) of `seconds` of the file from `at`. A file, not a pipe: a piped WAV has no
    length in its header and the fingerprint library rejects it."""
    with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
        subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", f"{at:.1f}", "-t", str(seconds),
                        "-i", path, "-ac", "1", "-ar", "16000", tmp.name], capture_output=True, check=True,
                       timeout=120)
        return tmp.read()


def result(at, answer):
    """Shazam answer -> the dict for one offset (see the module docstring)."""
    track = (answer or {}).get("track") or {}
    if not track.get("title") or not track.get("subtitle"):
        return {"at": at}
    return {"at": at, "artist": track["subtitle"], "title": track["title"], "key": str(track.get("key") or "")}


UNREADABLE = "unreadable: "  # ffmpeg cannot decode the file: no later run will do better (identify.py)


async def run(path, offsets, recognize, limited=(), gap=GAP, rate_wait=RATE_WAIT, cut=fragment):
    """recognize(bytes) -> Shazam answer (awaitable); `limited`: exception types that mean HTTP 429."""
    out, waited, stopped = [], False, ""
    for n, at in enumerate(offsets):
        if stopped:
            out.append({"at": at, "error": stopped})
            continue
        if n:
            await asyncio.sleep(gap)
        try:
            try:
                audio = cut(path, at)
            except subprocess.CalledProcessError as e:
                out.append({"at": at, "error": f"{UNREADABLE}ffmpeg: {(e.stderr or b'').decode(errors='replace')[:150]}"})
                continue
            try:
                answer = await asyncio.wait_for(recognize(audio), TIMEOUT)
            except limited:
                if waited:
                    raise
                waited = True
                await asyncio.sleep(rate_wait)
                answer = await asyncio.wait_for(recognize(audio), TIMEOUT)
            out.append(result(at, answer))
        except limited as e:  # the limit holds: do not hammer the service with the rest
            stopped = f"{type(e).__name__}: {str(e)[:150]}"
            out.append({"at": at, "error": stopped})
        except Exception as e:  # noqa: BLE001 - network, decoder, library: this fragment is "not checked"
            out.append({"at": at, "error": f"{type(e).__name__}: {str(e)[:150]}"})
    return out


def identify(path, offsets):
    from aiohttp_retry import ExponentialRetry
    from shazamio import HTTPClient, Shazam
    from shazamio.exceptions import RateLimited

    async def main():
        # shazamio's default repeats a 429 twenty times with growing pauses (minutes per request).
        client = HTTPClient(retry_options=ExponentialRetry(attempts=2, statuses={500, 502, 503, 504}))
        try:
            return await run(path, offsets[:MAX_OFFSETS], Shazam(http_client=client).recognize, (RateLimited,))
        finally:
            await client.close()

    return asyncio.run(main())
