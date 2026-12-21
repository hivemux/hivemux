"""fsguard (bin/hivemux-fsguard check): fseventsd above the limit gets its diagnostics saved as the user, then is
restarted; below it nothing happens. Fakes stand in for the root tools."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, shutil, subprocess, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")

FAKES = {
    "pgrep": "#!/bin/sh\necho 4242\n",
    "footprint": "#!/bin/sh\necho \"fseventsd [4242]: 64-bit    Footprint: $FAKE_FP (16384 bytes per page)\"\n",
    "ps": "#!/bin/sh\necho 9000\n",
    "vmmap": "#!/bin/sh\necho vmmap \"$@\"\n",
    "sample": "#!/bin/sh\necho sample \"$@\"\n",
    "log": "#!/bin/sh\necho log \"$@\"\n",
    "killall": "#!/bin/sh\necho \"$@\" >> \"$FAKE_KILLED\"\n",
    "sudo": "#!/bin/sh\n[ \"$1\" = -u ] && shift 2\nexec \"$@\"\n",
    "dscl": "#!/bin/sh\necho \"NFSHomeDirectory: $FAKE_HOME\"\n",
    "logger": "#!/bin/sh\necho \"$@\" >> \"$FAKE_LOGGED\"\n",
}


class FsGuard(unittest.TestCase):
    def run_check(self, fp, home_writable=True):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        fakes = os.path.join(tmp, "fakes")
        os.makedirs(fakes)
        for n, body in FAKES.items():
            with open(os.path.join(fakes, n), "w") as f:
                f.write(body)
            os.chmod(os.path.join(fakes, n), 0o755)
        home = os.path.join(tmp, "home")
        os.makedirs(home)
        if not home_writable:
            os.chmod(home, 0o500)
            self.addCleanup(os.chmod, home, 0o700)
        killed = os.path.join(tmp, "killed")
        self.logged = os.path.join(tmp, "logged")
        env = dict(os.environ, HIVEMUX_FSGUARD_PATH=fakes + ":/usr/bin:/bin", FAKE_FP=fp, FAKE_HOME=home,
                   FAKE_KILLED=killed, FAKE_LOGGED=self.logged)
        r = subprocess.run(["/bin/sh", os.path.join(BIN, "hivemux-fsguard"), "check", "someone"], env=env,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        diag = os.path.join(home, ".local", "share", "hivemux", "diag")
        return os.path.exists(killed), diag

    def test_unwritable_home_restarts_without_a_root_written_folder(self):
        restarted, diag = self.run_check("5.2 GB", home_writable=False)
        self.assertTrue(restarted)
        self.assertFalse(os.path.exists(diag))
        self.assertIn("no diagnostics", open(self.logged).read())
        with open(os.path.join(BIN, "hivemux-fsguard")) as f:
            self.assertNotIn("/var/tmp", f.read())

    def test_above_the_limit_saves_diagnostics_then_restarts(self):
        restarted, diag = self.run_check("5.2 GB")
        self.assertTrue(restarted)
        runs = [d for d in os.listdir(diag) if d.startswith("fseventsd-")]
        self.assertEqual(len(runs), 1)
        self.assertEqual(sorted(os.listdir(os.path.join(diag, runs[0]))),
                         ["footprint.txt", "log.txt", "sample.txt", "vmmap.txt", "why.txt"])
        self.assertIn("5324MB", open(os.path.join(diag, runs[0], "why.txt")).read())
        self.assertIn("restarted fseventsd", open(os.path.join(diag, "fsguard.log")).read())

    def test_below_the_limit_does_nothing(self):
        for fp in ("812 MB", "3.9 GB", "900 KB"):
            restarted, diag = self.run_check(fp)
            self.assertFalse(restarted, fp)
            self.assertFalse(os.path.exists(diag), fp)

    def test_the_daemon_runs_a_root_owned_copy(self):
        with open(os.path.join(BIN, "hivemux-fsguard")) as f:
            src = f.read()
        self.assertIn('COPY=/Library/PrivilegedHelperTools/hivemux-fsguard', src)
        self.assertIn('<string>$COPY</string><string>check</string>', src)
        self.assertIn('chown root:wheel "$COPY"', src)


if __name__ == "__main__":
    unittest.main()
