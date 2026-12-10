#!/usr/bin/env python3
"""RTSP stays inside the go2rtc container (HOM-1422). Run: python3 .ai/modules/ezviz-proxy/kod/test_rtsp_loopback.py"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def settings(name):
    """File content without comment lines."""
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return "".join(line for line in f if not line.lstrip().startswith("#"))


class RtspLoopback(unittest.TestCase):
    def test_go2rtc_listens_on_loopback(self):
        # Not empty either: the same port takes the {output} of the sources.
        self.assertRegex(settings("go2rtc.yaml"), re.compile(r'^rtsp:\n  listen: "127\.0\.0\.1:8554"$', re.M))

    def test_compose_does_not_publish_rtsp(self):
        self.assertNotIn("8554", settings("docker-compose.yml"))


if __name__ == "__main__":
    unittest.main()
