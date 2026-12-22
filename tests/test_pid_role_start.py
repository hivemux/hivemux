"""A reply address uds:/…/<pid>.sock: a live pid is taken from pids.tsv only when its start time matches the record."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, sys, tempfile, time, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_pr", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_team_pr", loader))
loader.exec_module(team)


class PidRole(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, ".hivemux"))
        self.me = str(os.getpid())
        self.start = team.proc_start(self.me)
        self.rows = lambda *r: open(os.path.join(self.d, ".hivemux", "pids.tsv"), "w").write("".join("\t".join(x) + "\n" for x in r))

    def test_live_pid_needs_the_recorded_start(self):
        now = str(int(time.time()) - 5)
        self.assertTrue(self.start)
        self.rows((now, self.me, "dev", "Mon Jan  1 00:00:00 2001"), (now, "999999", "qa", ""))
        self.assertIsNone(team.pid_role(self.d, self.me, int(now) + 10, self.start))          # another process had this pid
        self.rows((now, self.me, "dev", self.start))
        self.assertEqual(team.pid_role(self.d, self.me, int(now) + 10, self.start), "dev")
        self.rows((now, self.me, "dev"))                                                       # old row, no start: not trusted for a live pid
        self.assertIsNone(team.pid_role(self.d, self.me, int(now) + 10, self.start))

    def test_dead_pid_still_reads_from_the_book(self):
        now = str(int(time.time()) - 5)
        self.rows((now, "999999", "qa", "x"))
        self.assertEqual(team.pid_role(self.d, "999999", int(now) + 10, None), "qa")


if __name__ == "__main__":
    unittest.main()
