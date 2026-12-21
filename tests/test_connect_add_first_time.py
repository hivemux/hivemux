import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CONNECT = os.path.join(HERE, "..", "bin", "hivemux-connect")


class ConnectAddFirstTimeTest(unittest.TestCase):
    def test_add_with_unknown_host_key_asks_for_setup(self):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", d]))
        fake = os.path.join(d, "fakessh")
        with open(fake, "w") as f:
            f.write('#!/bin/sh\necho "Host key verification failed." >&2\nexit 255\n')
        os.chmod(fake, 0o755)
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": d,
            "XDG_DATA_HOME": d,
            "TMPDIR": d,
            "HIVEMUX_LANG": "en",
            "HIVEMUX_PORTS": "0",
            "LANG": "C",
            "HIVEMUX_SSH": fake,
        }
        r = subprocess.run(["/bin/bash", CONNECT, "--add", "h1"], env=env, cwd=d,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        # no terminal: the first-connection case is handed to the caller (exit 4), not a plain failure
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("First connection", r.stderr)


if __name__ == "__main__":
    unittest.main()
