import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CONNECT = os.path.join(HERE, "..", "bin", "hivemux-connect")


class ConnectMoshEnvTest(unittest.TestCase):
    def start(self, mosh_rc):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", d]))
        fakebin = os.path.join(d, "bin")
        os.mkdir(fakebin)
        # a real mosh may sit in the brew dirs the script puts first on PATH, so stand in for it
        # with a shell function (BASH_ENV), which wins over any PATH lookup
        benv = os.path.join(d, "benv.sh")
        with open(benv, "w") as f:
            f.write('mosh() { echo "MOSH_LANG=[$LANG] LC_ALL=[$LC_ALL]"; return %d; }\n' % mosh_rc)
        env = {
            "PATH": fakebin + ":/usr/bin:/bin",
            "HOME": d,
            "XDG_DATA_HOME": d,
            "TMPDIR": d,
            "HIVEMUX_LANG": "en",
            "HIVEMUX_PORTS": "0",
            "LANG": "C",
            "BASH_ENV": benv,
        }
        self._mosh(d)
        return subprocess.Popen(["/bin/bash", CONNECT, "h1"], env=env, cwd=d,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, universal_newlines=True)

    def _mosh(self, d):
        os.makedirs(os.path.join(d, "hivemux"), exist_ok=True)
        with open(os.path.join(d, "hivemux", "remote-hosts"), "w") as f:
            f.write("h1 mosh\n")
        return True

    def test_mosh_gets_utf8_locale(self):
        proc = self.start(0)
        self.addCleanup(proc.kill)
        out, _ = proc.communicate("\n", timeout=30)
        self.assertIn("MOSH_LANG=[en_US.UTF-8]", out)

    def test_failed_mosh_keeps_window_open(self):
        proc = self.start(3)
        self.addCleanup(proc.kill)
        # wait for the (stand-in) mosh to have run and failed
        seen = ""
        while "MOSH_LANG" not in seen:
            line = proc.stdout.readline()
            if not line:
                break
            seen += line
        self.assertIn("MOSH_LANG", seen)
        # the window must stay open, waiting for Enter
        time.sleep(1)
        self.assertIsNone(proc.poll(), "exited at once after mosh failed")
        proc.stdin.write("\n")
        proc.stdin.flush()
        self.assertEqual(proc.wait(timeout=20), 3)


if __name__ == "__main__":
    unittest.main()
