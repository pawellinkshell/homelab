"""Shared Firefly III API call for the CSV importers in .ai/modules/firefly/kod/finanse (HOM-632).

call(method, path, token, body=None) -> (status, json): retries network errors and 5xx up to
4 times; 4xx returns at once. status 0 = no answer. Base URL: env FIREFLY_URL.
Importers do `from firefly_api import call`, so tests patch `<importer>.call`, not this module.
"""
import json
import os
import urllib.error
import urllib.request

API = os.environ.get("FIREFLY_URL", "http://192.168.51.12:8100") + "/api/v1"


def call(method, path, token, body=None):
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body else None, method=method,
        headers={"Authorization": "Bearer " + token, "Accept": "application/json", "Content-Type": "application/json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw = resp.read()
                return resp.status, (json.loads(raw) if raw else {})
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == 3:
                return e.code, {"error": e.read().decode()[:300]}
        except Exception as e:
            if attempt == 3:
                return 0, {"error": str(e)}
    return 0, {"error": "no attempt made"}  # unreachable; keeps the return type a tuple
