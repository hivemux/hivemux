import importlib.machinery, importlib.util, os, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envprobe  # noqa: E402
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_t", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_t", l)); l.exec_module(T)


@unittest.skipUnless(envprobe.tmux_server(), "this environment does not allow a tmux server of its own")
class ViaTmux(unittest.TestCase):
    def test_runs_command_under_tmux_and_returns_output(self):
        sock = "hmtest-%d" % os.getpid()
        subprocess.run(["tmux", "-L", sock, "new-session", "-d", "-s", "x"], check=True,
                       env={k: v for k, v in os.environ.items() if k not in ("TMUX", "TMPDIR", "TMUX_TMPDIR")})
        old = T.TMUX
        wrap = tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False)
        wrap.write('#!/bin/sh\nunset TMUX TMPDIR TMUX_TMPDIR\nexec tmux -L %s "$@"\n' % sock); wrap.close(); os.chmod(wrap.name, 0o755)
        T.TMUX = wrap.name
        try:
            with tempfile.TemporaryDirectory() as d:
                r = T.via_tmux(["sh", "-c", "cat; echo bad >&2; exit 3"], "hello", d, {})
            self.assertEqual((r.returncode, r.stdout, r.stderr.strip()), (3, "hello", "bad"))
        finally:
            T.TMUX = old
            os.unlink(wrap.name)
            subprocess.run(["tmux", "-L", sock, "kill-server"])


if __name__ == "__main__":
    unittest.main()
