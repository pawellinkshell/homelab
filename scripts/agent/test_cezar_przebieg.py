"""Tests for cezar_przebieg (HOM-631): the shared reader of a Cezar run's event history."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cezar_przebieg as cp  # noqa: E402


def ev(text, kind="message", typ="item.completed"):
    return "event: item\ndata: %s\n" % json.dumps({"type": typ, "item": {"kind": kind, "text": text}})


def stream(*blocks):
    return "\n".join(blocks) + "\n"


class LastMarked(unittest.TestCase):
    def test_verdict_takes_last_message_with_marker(self):
        raw = stream(ev("Head: abc\nVERDICT: fail"), ev("thinking"), ev("Head: abc\nVERDICT: pass"),
                     ev("CEZ:DONE"))
        self.assertEqual(cp.last_marked(raw, "VERDICT:"), "Head: abc\nVERDICT: pass")

    def test_hygiene_marker(self):
        raw = stream(ev("VERDICT: pass"), ev("HYGIENE: 2\n- a\n- b"), ev("done"))
        self.assertEqual(cp.last_marked(raw, "HYGIENE:"), "HYGIENE: 2\n- a\n- b")

    def test_default_when_no_marker(self):
        raw = stream(ev("nothing here"))
        self.assertEqual(cp.last_marked(raw, "VERDICT:"), "")
        self.assertEqual(cp.last_marked(raw, "VERDICT:", "(none)"), "(none)")
        self.assertEqual(cp.last_marked("", "HYGIENE:"), "")
        self.assertEqual(cp.last_marked(None, "HYGIENE:", "x"), "x")

    def test_skips_other_events_and_bad_data(self):
        raw = stream(ev("VERDICT: tool", kind="tool"), ev("VERDICT: started", typ="item.started"),
                     "data: not json\n", "data: 5\n", ": keepalive\n", ev("VERDICT: real"))
        self.assertEqual(cp.messages(raw), ["VERDICT: real"])

    def test_multiline_data(self):
        # SSE joins multi-line data with "\n"; JSON accepts it between tokens.
        raw = 'data: {"type": "item.completed",\ndata: "item": {"kind": "message", "text": "VERDICT: pass"}}\n\n'
        self.assertEqual(cp.last_marked(raw, "VERDICT:"), "VERDICT: pass")


if __name__ == "__main__":
    unittest.main()
