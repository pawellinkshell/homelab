#!/usr/bin/env python3
"""Tests of render.py: the exact Serve file, and nodes that match docker-compose.yml."""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render  # noqa: E402


class Render(unittest.TestCase):
    def setUp(self):
        self.files = render.render({n: {"url": f"http://192.0.2.1:{i}", "tailnet": f"n{i}"}
                                    for i, n in enumerate(render.NODES, 80)})

    def test_serve_file(self):
        self.assertEqual(self.files["ts-config/ha/serve.json"],
                         '{"TCP":{"443":{"HTTPS":true}},"Web":{"${TS_CERT_DOMAIN}:443":'
                         '{"Handlers":{"/":{"Proxy":"http://192.0.2.1:81"}}}}}\n')
        self.assertEqual(self.files["ts-config/zdjecia/nazwa.conf"], "TS_HOSTNAME=n80\n")
        for name in self.files:  # app-deploy refuses the whole stack over one such name
            self.assertNotRegex(name, r"\.env|secret|token|pass|/\.")
        self.assertNotIn("Funnel", json.dumps(self.files))

    def test_every_node_has_a_name_and_a_config(self):
        """A node without `hostname:` or TS_HOSTNAME would join the tailnet under its container id."""
        with open(os.path.join(HERE, "docker-compose.yml"), encoding="utf-8") as f:
            services = re.split(r"^  (\w+):\n", f.read().split("\nservices:\n")[1], flags=re.M)[1:]
        services = dict(zip(services[::2], services[1::2]))
        self.assertEqual(set(services), set(render.NODES.values()))
        for node, text in services.items():
            self.assertIn(f"./ts-config/{node}:/config:ro", text)
            self.assertIn(f"./ts-state/{node}:", text)
            if node in render.NAMED_BY_OFFER:
                self.assertIn(f"env_file: [./ts-config/{node}/nazwa.conf]", text)
                self.assertNotIn("hostname:", text)
            else:
                self.assertIn(f"hostname: {node}\n", text)


if __name__ == "__main__":
    unittest.main()
