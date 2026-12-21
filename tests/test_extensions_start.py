import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import shutil
import os
import subprocess
import tempfile
import time
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
SHARE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "share")


class ExtensionsStartTest(unittest.TestCase):
    """hivemux starts each extension's background work when its tmux server loads its settings, without waiting
    on any of them: a slow or failing one changes nothing."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hivemux-ext-start-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.rec = os.path.join(self.tmp, "rec")
        self.pid = os.path.join(self.tmp, "slow.pid")
        fakes = {
            "rec": 'printf "%s %s\\n" "$*" "$HIVEMUX_BIN" >> "{rec}"'.format(rec=self.rec),
            "slow": 'echo $$ > "{pid}"; sleep 30'.format(pid=self.pid),
            "broken": "exit 2",
        }
        for name, body in fakes.items():
            p = os.path.join(self.tmp, "hivemux-" + name)
            with open(p, "w") as f:
                f.write("#!/bin/sh\n" + body + "\n")
            os.chmod(p, 0o755)
        self.env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE")}
        self.env["PATH"] = self.tmp + ":/usr/bin:/bin"

    def tearDown(self):
        try:
            with open(self.pid) as f:
                os.kill(int(f.read()), 9)
        except (OSError, ValueError):
            pass

    def wait_for(self, path, secs=5):
        end = time.time() + secs
        while time.time() < end and not os.path.exists(path):
            time.sleep(0.05)
        return os.path.exists(path)

    def test_each_extension_is_asked_to_start_and_nothing_waits(self):
        t = time.time()
        r = subprocess.run([os.path.join(BIN, "hivemux"), "extensions-start"], env=self.env, capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertLess(time.time() - t, 3, "a slow extension held hivemux up")
        self.assertTrue(self.wait_for(self.rec), "the extension was not asked to start")
        with open(self.rec) as f:
            args, _, bindir = f.read().strip().partition(" ")
        self.assertEqual(args, "background")
        self.assertEqual(os.path.realpath(bindir), os.path.realpath(BIN))
        self.assertTrue(self.wait_for(self.pid), "the slow one was not started")

    def test_the_tmux_settings_start_them_in_the_background(self):
        with open(os.path.join(SHARE, "hivemux.tmux")) as f:
            line = [l for l in f if "extensions-start" in l and not l.startswith("#")]
        self.assertEqual(len(line), 1)
        self.assertTrue(line[0].startswith("run-shell -b "), line[0])


if __name__ == "__main__":
    unittest.main()
