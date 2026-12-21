import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import shutil
import importlib.machinery, importlib.util, os, sys, tempfile, time, unittest
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")


def sid(n):
    return "%08d-1111-1111-1111-111111111111" % n


class History(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.saved = dict(os.environ)
        os.environ["HOME"], os.environ["XDG_DATA_HOME"] = os.path.join(self.d, "home"), os.path.join(self.d, "data")
        sys.path.insert(0, BIN)
        l = importlib.machinery.SourceFileLoader("hmsess", os.path.join(BIN, "hivemux-sessions"))
        self.S = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmsess", l)); l.exec_module(self.S)
        self.T = T = self.S.team_module()
        self.live = sid(999)
        T.pane_sids = lambda: self.live
        T.team_folders = lambda: self.teams
        self.teams = set()
        self.S.team_module = lambda: T
        self.proj = os.path.join(self.d, "home", ".claude", "projects", "-x")
        os.makedirs(self.proj)
        os.makedirs(os.path.dirname(self.S.LOG))
        old = time.time() - 7200
        with open(self.S.LOG, "w") as f:
            for key, base in (("a:1.2", 0), ("b:1.2", 10)):
                for n in range(1, 6):
                    f.write(f"1\t{key}\t{sid(base + n)}\n")
                    p = os.path.join(self.proj, sid(base + n) + ".jsonl")
                    open(p, "w").write("x")
                    os.utime(p, (old, old))
        for n in (50, 51):      # not in the history: opened outside hivemux / 이력에 없음: hivemux 밖에서 열림
            p = os.path.join(self.proj, sid(n) + ".jsonl")
            open(p, "w").write("x")
            os.utime(p, (old, old))

    def tearDown(self):
        os.environ.clear(); os.environ.update(self.saved)

    def left(self):
        return sorted(f[:8] for f in os.listdir(self.proj))

    def test_each_pane_keeps_its_last_three_and_unknown_ones_stay(self):
        n, _ = self.S.prune()
        self.assertEqual(n, 4)
        self.assertEqual(self.left(), ["00000003", "00000004", "00000005", "00000013", "00000014", "00000015", "00000050", "00000051"])

    def test_dry_run_removes_nothing(self):
        self.S.prune(dry=True)
        self.assertEqual(len(self.left()), 12)

    def test_no_tmux_server_removes_nothing(self):
        self.live = None
        self.assertEqual(self.S.prune(), (0, 0))
        self.assertEqual(len(self.left()), 12)
        log = open(os.path.join(self.d, "data", "hivemux", "deleted.log")).read()
        self.assertIn("refused", log)

    def test_a_teams_conversation_recorded_here_stays_and_removals_are_logged(self):
        # a restarted tmux lost a role pane's mark: its conversation was written here, but it is the team's
        # 다시 뜬 tmux 가 역할 칸의 표시를 잃어 여기 적혔지만 팀의 대화다
        team = os.path.join(self.d, "proj")
        os.makedirs(os.path.join(team, ".hivemux"))
        open(os.path.join(team, ".hivemux", "sessions.tsv"), "w").write(f"dev\t{sid(1)}\ndev\t{sid(99)}\n")
        self.teams = {team}
        n, _ = self.S.prune()
        self.assertEqual(n, 3)
        self.assertIn("00000001", self.left())
        rows = [l.split("\t") for l in open(os.path.join(self.d, "data", "hivemux", "deleted.log"))]
        self.assertEqual(sorted(r[2][:8] for r in rows if r[1] == "removed"), ["00000002", "00000011", "00000012"])
        self.assertEqual([r[2][:8] for r in rows if r[1] == "kept"], ["00000001"])
        self.assertIn("pane a:1.2", next(r[4] for r in rows if r[2][:8] == "00000002"))

    def test_one_kept_now_is_looked_at_again_later(self):
        # written lately or held by a pane: kept now and still in the history, so it goes once that ends
        # 최근에 쓰였거나 칸이 잡은 것: 지금은 남고 이력에도 남아, 그것이 끝나면 지워진다
        now = time.time()
        os.utime(os.path.join(self.proj, sid(1) + ".jsonl"), (now, now))
        self.live = sid(999) + "\n" + sid(2)
        self.S.prune()
        self.assertIn("00000001", self.left())
        self.assertIn("00000002", self.left())
        old = now - 7200
        os.utime(os.path.join(self.proj, sid(1) + ".jsonl"), (old, old))
        self.live = sid(999)
        self.S.prune()
        self.assertNotIn("00000001", self.left())
        self.assertNotIn("00000002", self.left())
        self.assertNotIn(sid(1), open(self.S.LOG).read())     # gone, so forgotten / 지웠으니 이력에서도 뺀다


if __name__ == "__main__":
    unittest.main()
