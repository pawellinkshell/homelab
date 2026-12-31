#!/usr/bin/env python3
"""Draw the Tailscale Serve file of every node from the needs of module.yaml (HOM-2144).

Run by the contract generator (`render` in module.yaml): stdin {"needs": {...}}, stdout {file: text}.
"""
import json
import sys

# need in module.yaml -> node (service and folder name in docker-compose.yml)
NODES = {"photos": "zdjecia", "assistant": "ha", "files": "pliki", "availability": "status", "containers": "kontenery"}
# Nodes whose tailnet name is not in docker-compose.yml, because it is the name of another module.
NAMED_BY_OFFER = ("zdjecia",)


def render(needs):
    files = {}
    for need, node in NODES.items():
        serve = {"TCP": {"443": {"HTTPS": True}},
                 "Web": {"${TS_CERT_DOMAIN}:443": {"Handlers": {"/": {"Proxy": needs[need]["url"]}}}}}
        files[f"ts-config/{node}/serve.json"] = json.dumps(serve, separators=(",", ":")) + "\n"
        if node in NAMED_BY_OFFER:  # not *.env: app-deploy refuses such a name as a secret
            files[f"ts-config/{node}/nazwa.conf"] = f"TS_HOSTNAME={needs[need]['tailnet']}\n"
    return files


if __name__ == "__main__":
    print(json.dumps(render(json.load(sys.stdin)["needs"])))
