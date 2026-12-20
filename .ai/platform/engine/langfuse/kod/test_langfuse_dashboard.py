#!/usr/bin/env python3
import importlib.util
import pathlib
import unittest
from importlib.machinery import SourceFileLoader

HERE = pathlib.Path(__file__).resolve().parent
loader = SourceFileLoader("langfuse_dashboard", str(HERE / "langfuse-dashboard"))
spec = importlib.util.spec_from_loader(loader.name, loader)
ld = importlib.util.module_from_spec(spec)
loader.exec_module(ld)

BASE = "/api/public/unstable"


class Fake:
    """Enough of the unstable dashboard API, in memory."""

    def __init__(self, data=()):
        self.dashboards, self.widgets, self.writes, self.data = {}, {}, [], list(data)

    def __call__(self, method, path, body=None):
        if path.startswith("/api/public/v2/metrics"):
            return {"data": self.data}
        parts = path[len(BASE) + 1:].split("?")[0].split("/")
        if method != "GET":
            self.writes.append((method, path))
        if parts == ["dashboards"]:
            if method == "GET":
                return {"data": list(self.dashboards.values()), "meta": {"totalPages": 1}}
            d = dict(body, id=f"d{len(self.dashboards)}", definition={"widgets": []})
            self.dashboards[d["id"]] = d
            return d
        if parts[0] == "dashboards" and len(parts) == 2:
            return self.dashboards[parts[1]]
        if parts[0] == "dashboards":
            p = dict(body, id=f"p{len(self.widgets)}")
            self.dashboards[parts[1]]["definition"]["widgets"].append(p)
            return p
        if method == "POST":
            w = dict(body, id=f"w{len(self.widgets)}")
        else:
            w = self.widgets[parts[1]] if body is None else dict(self.widgets[parts[1]], **body)
        self.widgets[w["id"]] = w
        return w


class Dashboard(unittest.TestCase):
    def setUp(self):
        self.definition = ld.load()

    def test_second_run_creates_nothing(self):
        api = Fake()
        ld.apply(self.definition, api)
        ld.apply(self.definition, api)
        n = len(self.definition["widgets"])
        self.assertEqual(len(api.dashboards), 1)
        self.assertEqual(len(api.widgets), n)
        self.assertEqual(len(api.dashboards["d0"]["definition"]["widgets"]), n)
        self.assertEqual(sum(m == "POST" for m, _ in api.writes), 1 + 2 * n)

    def test_widget_added_mid_definition_goes_after_existing_tiles(self):
        api = Fake()
        ld.apply(dict(self.definition, widgets=self.definition["widgets"][1:]), api)
        ld.apply(self.definition, api)
        cells = [(p["x"], p["y"]) for p in api.dashboards["d0"]["definition"]["widgets"]]
        self.assertEqual(len(set(cells)), len(self.definition["widgets"]))

    def test_check_names_empty_widgets(self):
        names = [w["name"] for w in self.definition["widgets"]]
        self.assertEqual(ld.empty(self.definition, Fake()), names)
        self.assertEqual(ld.empty(self.definition, Fake([{"count_count": "0"}])), names)
        self.assertEqual(ld.empty(self.definition, Fake([{"other": "3"}])), names,
                         "a row without the widget's own metric is not data")

    def test_check_passes_on_data(self):
        class Full(Fake):
            def __call__(self, method, path, body=None):
                import json
                import urllib.parse
                q = json.loads(urllib.parse.parse_qs(path.split("?", 1)[1])["query"][0])
                return {"data": [{f"{m['aggregation']}_{m['measure']}": 1 for m in q["metrics"]}]}

        self.assertEqual(ld.empty(self.definition, Full()), [])

    def test_cost_widgets_leave_out_the_duplicate_orca_environment(self):
        for w in self.definition["widgets"]:
            if any(m["measure"] in ("totalCost", "costByType") for m in w["metrics"]):
                self.assertIn({"column": "environment", "operator": "none of", "value": ["orca"],
                               "type": "stringOptions"}, w["filters"], w["name"])


if __name__ == "__main__":
    unittest.main()
