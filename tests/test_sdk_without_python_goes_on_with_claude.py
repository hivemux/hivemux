"""bin/hivemux-sdk with no Python 3.10+ to make its venv on: one notice line, then plain Claude Code (never a stop)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, subprocess, sys, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")


class SdkWithoutPython(unittest.TestCase):
    def test_goes_on_with_claude(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "claude"), "w") as f:
                f.write('#!/bin/sh\necho "CLAUDE-RAN $@"\n')
            os.chmod(os.path.join(tmp, "claude"), 0o755)
            env = {"PATH": tmp + os.pathsep + "/usr/bin" + os.pathsep + "/bin", "HOME": tmp, "XDG_DATA_HOME": tmp, "TMUX_TMPDIR": tmp}
            # the machine's own Pythons are found by name on PATH: say there is none
            code = ("import sys, importlib.machinery as m, importlib.util as u\n"
                    "sys.path.insert(0, %r)\n"
                    "l = m.SourceFileLoader('hivemux_sdk', %r); sp = u.spec_from_loader('hivemux_sdk', l); mod = u.module_from_spec(sp); l.exec_module(mod)\n"
                    "mod.python_for_venv = lambda: None\n"
                    "mod.main(['--resume', 'abc'])\n") % (BIN, os.path.join(BIN, "hivemux-sdk"))
            r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
            self.assertIn("CLAUDE-RAN --resume abc", r.stdout)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("3.10", r.stderr)


if __name__ == "__main__":
    unittest.main()
