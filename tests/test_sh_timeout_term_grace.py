"""A timed-out watch/check gets SIGTERM first (its trap runs), SIGKILL only after a short grace."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, sys, tempfile, time, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_tg", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_tg", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)


class TermGrace(unittest.TestCase):
    def setUp(self):
        self.scale = team.time_scale
        team.time_scale = lambda: 10          # grace 1 s
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        team.time_scale = self.scale

    def alive(self, pidfile):
        pid = int(open(pidfile).read())
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False

    def test_trap_runs_on_timeout(self):
        m, pf = os.path.join(self.d, "marker"), os.path.join(self.d, "pid")
        cmd = "trap 'echo cleaned > %s; exit 0' TERM; sleep 30 & echo $! > %s; wait" % (m, pf)
        rc, _ = team._sh(cmd, self.d, 1)
        self.assertEqual(rc, 124)
        self.assertTrue(os.path.exists(m), "TERM trap did not run")

    def test_term_ignoring_script_killed_after_grace(self):
        pf = os.path.join(self.d, "pid")
        cmd = "trap '' TERM; (trap '' TERM; sleep 30) & echo $! > %s; while :; do sleep 1; done" % pf
        t = time.time()
        rc, _ = team._sh(cmd, self.d, 1)
        took = time.time() - t
        self.assertEqual(rc, 124)
        self.assertGreater(took, 1.8)         # waited the grace
        self.assertLess(took, 8)
        time.sleep(0.3)
        self.assertFalse(self.alive(pf), "group survived SIGKILL")


if __name__ == "__main__":
    unittest.main()
