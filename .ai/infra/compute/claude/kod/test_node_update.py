#!/usr/bin/env python3
"""Tests for .ai/infra/compute/claude/kod/node-update (HOM-374): HOME in a temp dir, stub curl/npm on PATH."""
import hashlib
import io
import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("node-update")
VER = "v22.99.1"

CURL = """#!/usr/bin/env bash
out=""; url=""
while [ $# -gt 0 ]; do case "$1" in -o) out=$2; shift 2 ;; -*) shift ;; *) url=$1; shift ;; esac; done
case "$url" in
  */index.json) cat "$STUB/index.json" ;;
  */SHASUMS256.txt) cp "$STUB/SHASUMS256.txt" "$out" ;;
  */node-*.tar.xz) cp "$STUB/node.tar.xz" "$out" ;;
  *claude-hud*) cp "$STUB/hud.tgz" "$out" ;;
  */okf-agent-memory/*/checksums.txt) cp "$STUB/okf-checksums.txt" "$out" ;;
  */okf-agent-memory/*/okf-linux-*) cp "$STUB/okf" "$out" ;;
  */cli/cli/*_checksums.txt) cp "$STUB/gh-checksums.txt" "$out" ;;
  */cli/cli/*.tar.gz) cp "$STUB/gh.tgz" "$out" ;;
  *) echo "stub curl: $url" >&2; exit 22 ;;
esac
"""
NPM = """#!/usr/bin/env bash
printf '#!/usr/bin/env bash\\necho 1.2.3\\n' > "$HOME/.local/bin/pyright"
chmod +x "$HOME/.local/bin/pyright"
"""


def make_tar(path, mode, files):
    with tarfile.open(path, mode) as t:
        for name, data in files.items():
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            ti.mode = 0o755
            t.addfile(ti, io.BytesIO(data))


class NodeUpdate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.home, self.stub = root / "home", root / "stub"
        self.home.mkdir()
        self.stub.mkdir()
        for n, body in (("curl", CURL), ("npm", NPM)):
            (self.stub / n).write_text(body)
            (self.stub / n).chmod(0o755)
        (self.stub / "index.json").write_text(
            '[{"version":"v24.1.0","lts":"Krypton"},{"version":"v22.99.2","lts":false},'
            '{"version":"%s","lts":"Jod"},{"version":"v22.1.0","lts":"Jod"}]' % VER)
        make_tar(self.stub / "node.tar.xz", "w:xz", {"n/bin/node": b"#!/bin/sh\n"})
        make_tar(self.stub / "hud.tgz", "w:gz", {"h/hud.mjs": b"//\n"})
        self.write_sums(self.stub / "node.tar.xz")

    def tearDown(self):
        self.tmp.cleanup()

    def write_sums(self, tarball, bad=False):
        h = "0" * 64 if bad else hashlib.sha256(tarball.read_bytes()).hexdigest()
        arch = {"x86_64": "x64", "aarch64": "arm64"}[os.uname().machine]
        (self.stub / "SHASUMS256.txt").write_text(f"{h}  node-{VER}-linux-{arch}.tar.xz\n")

    def run_script(self, *args):
        env = {"HOME": str(self.home), "STUB": str(self.stub),
               "PATH": f"{self.stub}:/usr/bin:/bin", "TMPDIR": self.tmp.name}
        return subprocess.run([str(SCRIPT), *args], env=env, capture_output=True, text=True)

    def current(self):
        return self.home / ".local/share/node/current"

    def test_installs_newest_lts_of_major(self):
        r = self.run_script("node")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(os.readlink(self.current()).rsplit("/", 1)[1], VER)
        self.assertTrue((self.home / ".local/bin/node").is_symlink())

    def test_checksum_mismatch_aborts(self):
        self.write_sums(self.stub / "node.tar.xz", bad=True)
        r = self.run_script("node")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(self.current().is_symlink())

    def test_current_version_is_skipped(self):
        self.run_script("node")
        self.assertIn("is current", self.run_script("node").stdout)

    def test_old_versions_removed(self):
        old = self.home / ".local/share/node/v22.0.0"
        old.mkdir(parents=True)
        self.run_script("node")
        self.assertFalse(old.exists())

    def test_hud_installed_then_skipped(self):
        self.assertEqual(self.run_script("hud").returncode, 0)
        self.assertTrue((self.home / ".local/share/claude-hud/hud.mjs").exists())
        self.assertIn("is current", self.run_script("hud").stdout)

    def test_pyright_logs_version(self):
        r = self.run_script("pyright")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("pyright 1.2.3", r.stdout)

    def okf_stub(self, bad=False):
        okf = self.stub / "okf"
        okf.write_text("#!/bin/sh\necho \"okf version $OKF_FAKE (OKF v0.2 specification)\"\n")
        h = "0" * 64 if bad else hashlib.sha256(okf.read_bytes()).hexdigest()
        arch = {"x86_64": "amd64", "aarch64": "arm64"}[os.uname().machine]
        (self.stub / "okf-checksums.txt").write_text(f"{'1' * 64}  bin/okf-darwin-{arch}\n{h}  bin/okf-linux-{arch}\n")

    def test_okf_installed_then_skipped(self):
        """HOM-452: pinned okf binary, checked against the release checksums.txt."""
        self.okf_stub()
        r = self.run_script("okf")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.home / ".local/bin/okf").exists())
        pinned = [ln.split("=", 1)[1] for ln in SCRIPT.read_text().splitlines() if ln.startswith("OKF_VERSION=")][0]
        env = {"HOME": str(self.home), "STUB": str(self.stub), "OKF_FAKE": pinned,
               "PATH": f"{self.stub}:/usr/bin:/bin", "TMPDIR": self.tmp.name}
        r = subprocess.run([str(SCRIPT), "okf"], env=env, capture_output=True, text=True)
        self.assertIn("is current", r.stdout)

    def test_okf_checksum_mismatch_aborts(self):
        self.okf_stub(bad=True)
        r = self.run_script("okf")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.home / ".local/bin/okf").exists())

    def gh_stub(self, bad=False):
        pinned = [ln.split("=", 1)[1] for ln in SCRIPT.read_text().splitlines()
                  if ln.startswith("GH_VERSION=")]
        pinned = pinned[0] if pinned else "v0.0.0"
        arch = {"x86_64": "amd64", "aarch64": "arm64"}[os.uname().machine]
        name = f"gh_{pinned[1:]}_linux_{arch}"
        body = f"#!/bin/sh\necho 'gh version {pinned[1:]} (2026-10-26)'\n".encode()
        make_tar(self.stub / "gh.tgz", "w:gz", {f"{name}/bin/gh": body})
        h = "0" * 64 if bad else hashlib.sha256((self.stub / "gh.tgz").read_bytes()).hexdigest()
        (self.stub / "gh-checksums.txt").write_text(
            f"{'1' * 64}  gh_{pinned[1:]}_macOS_{arch}.zip\n{h}  {name}.tar.gz\n")

    def test_gh_installed_then_skipped(self):
        """HOM-757 A6: pinned gh in ~/.local/bin, checked against the release checksums."""
        self.gh_stub()
        r = self.run_script("gh")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.access(self.home / ".local/bin/gh", os.X_OK))
        self.assertIn("is current", self.run_script("gh").stdout)

    def test_gh_checksum_mismatch_aborts(self):
        self.gh_stub(bad=True)
        r = self.run_script("gh")
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertFalse((self.home / ".local/bin/gh").exists())

    def test_wsl_timer_installed(self):
        """HOM-1527: units run node-update from a fresh checkout of main, daily and persistent."""
        for n in ("git", "systemctl"):
            (self.stub / n).write_text(f'#!/bin/sh\necho "{n} $*" >> "$STUB/calls"\n')
            (self.stub / n).chmod(0o755)
        r = self.run_script("instaluj-wsl")
        self.assertEqual(r.returncode, 0, r.stderr)
        units = self.home / ".config/systemd/user"
        service = (units / "homelab-node-update.service").read_text()
        for tool in ("pyright", "okf", "gh"):
            self.assertIn("p=.ai/infra/compute/claude/kod/node-update; [ -e $$p ] || p=scripts/agent/node-update; "
                          f"exec $$p {tool}'\n", service)
        self.assertIn("pull --ff-only", service)
        self.assertIn("Persistent=true", (units / "homelab-node-update.timer").read_text())
        calls = (self.stub / "calls").read_text()
        self.assertIn("git clone", calls)
        self.assertIn("systemctl --user enable --now homelab-node-update.timer", calls)

    def test_bad_argument(self):
        self.assertEqual(self.run_script("zle").returncode, 2)


if __name__ == "__main__":
    unittest.main()
