import os
import re
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CONNECT = os.path.join(HERE, "..", "bin", "hivemux-connect")


class ConnectRemoteSshTest(unittest.TestCase):
    def test_connect_runs_ssh_to_host_and_remembers_it(self):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", d]))
        log = os.path.join(d, "ssh.log")
        fake = os.path.join(d, "fakessh")
        with open(fake, "w") as f:
            f.write('#!/bin/sh\nfor a in "$@"; do printf "%%s\\n" "$a"; done > %s\nexit 0\n' % log)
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
        r = subprocess.run(["/bin/bash", CONNECT, "otherbox"], env=env, cwd=d,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        args = open(log).read().split("\n")
        # a terminal is forced, the host is the one asked for, and the command there starts hivemux-attach
        self.assertIn("-t", args)
        self.assertIn("otherbox", args)
        # the command sent is the POSIX-wrapped script: each byte an octal escape; decode it to read it
        cmd = [a for a in args if a.startswith("/bin/sh -c ")]
        self.assertEqual(len(cmd), 1, args)
        script = re.sub(r"\\0([0-7]{3})", lambda m: chr(int(m.group(1), 8)), cmd[0])
        script = script.encode("latin-1").decode("utf-8", "replace")
        self.assertIn("hivemux-attach", script)
        self.assertIn("HIVEMUX_REMOTE=1", script)
        # the host is remembered as the last one connected to
        with open(os.path.join(d, "hivemux", "remote-last")) as f:
            self.assertEqual(f.read().strip(), "otherbox")


if __name__ == "__main__":
    unittest.main()
