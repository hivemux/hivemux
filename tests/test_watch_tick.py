"""H3: while a watch's own run hangs, the stall check still runs (tick); a timeout still stops it."""
import importlib.machinery, importlib.util, os, sys, tempfile, time, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_wt", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_wt", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)


class Tick(unittest.TestCase):
    def setUp(self):
        self.scale = team.time_scale
        team.time_scale = lambda: 50          # tick every 3 s

    def tearDown(self):
        team.time_scale = self.scale

    def test_tick_runs_while_command_runs(self):
        n = []
        t = time.time()
        rc, out = team._sh("sleep 7; echo hi", tempfile.gettempdir(), 30, tick=lambda: n.append(1))
        self.assertEqual((rc, out.strip()), (0, "hi"))
        self.assertGreaterEqual(len(n), 1)
        self.assertGreater(time.time() - t, 6)

    def test_timeout_still_stops_it(self):
        rc, _ = team._sh("sleep 30", tempfile.gettempdir(), 1, tick=lambda: None)
        self.assertEqual(rc, 124)

    def test_failing_tick_does_not_stop_the_run(self):
        def bad():
            raise RuntimeError("x")
        self.assertEqual(team._sh("sleep 4", tempfile.gettempdir(), 30, tick=bad)[0], 0)

    def test_no_tick_is_as_before(self):
        self.assertEqual(team._sh("echo a; exit 3", tempfile.gettempdir(), 5), (3, "a\n"))


class NoSession(unittest.TestCase):
    def test_runner_ends_when_no_session_is_found(self):
        folder = tempfile.mkdtemp()
        saved = {k: getattr(team, k) for k in ("folders", "watching_stalls", "deploy_follow_safe", "stall_follow", "time")}
        ticks = []
        team.folders = lambda: {}
        team.watching_stalls = lambda f: True        # a stale run record: watched forever before
        team.deploy_follow_safe = lambda f: ticks.append(1)
        team.stall_follow = lambda s, f: True
        def nap(n):
            if len(ticks) > 20:
                raise RuntimeError("runner did not end")
        team.time = type("T", (), {"time": staticmethod(time.time), "strftime": staticmethod(time.strftime),
                                   "sleep": staticmethod(nap)})
        try:
            team.watch_loop(folder)                 # returns, not an endless loop
        finally:
            for k, v in saved.items():
                setattr(team, k, v)
        self.assertEqual(len(ticks), team.NO_SESSION_TICKS + 1)

    def test_runner_restarts_itself_when_its_code_changes(self):
        folder = tempfile.mkdtemp()
        saved = {k: getattr(team, k) for k in ("code_sig", "folders", "deploy_follow_safe", "stall_follow", "watching_stalls")}
        execs, n = [], [0]
        def sig():
            n[0] += 1
            return n[0] > 1                 # the first call is the start; later calls differ
        team.code_sig, team.folders = sig, lambda: {}
        team.deploy_follow_safe, team.watching_stalls = lambda f: None, lambda f: False
        real = os.execv
        def fake(exe, argv):
            execs.append(argv)
            raise OSError("stop")
        os.execv = fake
        try:
            team.watch_loop(folder)
        finally:
            os.execv = real
            for k, v in saved.items():
                setattr(team, k, v)
        self.assertEqual(len(execs), 1)
        self.assertEqual(execs[0][-2:], ["watch-loop", folder])

    def test_watch_runner_is_off_under_tests(self):
        self.assertTrue(os.environ.get("HIVEMUX_NO_RUNNER"))


if __name__ == "__main__":
    unittest.main()
