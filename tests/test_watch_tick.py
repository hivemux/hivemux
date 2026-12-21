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


if __name__ == "__main__":
    unittest.main()
