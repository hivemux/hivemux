import shutil
import importlib.machinery, importlib.util, os, sys, tempfile, time, unittest
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_p", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_p", l)); l.exec_module(T)


def sid(n):
    return "%08d-0000-0000-0000-000000000000" % n


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.home = os.path.join(self.d, "home")
        self.folder = os.path.join(self.d, "proj")
        os.makedirs(os.path.join(self.folder, ".hivemux"))
        self.proj = os.path.join(self.home, ".claude", "projects", "-p")
        os.makedirs(self.proj)
        self.env = dict(os.environ)
        os.environ["HOME"], os.environ["XDG_DATA_HOME"] = self.home, os.path.join(self.d, "data")
        self.saved = (T.project, T.tmux, T.load, T.pane_sids, T.team_folders)
        T.project = lambda s: (s, self.folder)
        T.load = lambda d: {"role": [{"id": "dev"}, {"id": "qa"}]}
        self.live = sid(999)            # some pane holds some other conversation / 다른 대화를 잡은 칸
        T.tmux = lambda *a: ""
        T.pane_sids = lambda: self.live
        T.team_folders = lambda: {self.folder}
        with open(os.path.join(self.folder, ".hivemux", "sessions.tsv"), "w") as f:
            for r in ("dev", "qa"):
                for n in range(1, 7):
                    f.write(f"{r}\t{sid(n + (0 if r == 'dev' else 10))}\n")
        old = time.time() - 7200
        for r in (0, 10):
            for n in range(1, 7):
                p = os.path.join(self.proj, sid(n + r) + ".jsonl")
                open(p, "w").write("x" * 100)
                os.utime(p, (old, old))
                os.makedirs(os.path.join(self.proj, sid(n + r), "subagents"))
                a = os.path.join(self.proj, sid(n + r), "subagents", "a.jsonl")
                open(a, "w").write("y" * 50)
                os.utime(a, (old, old))

    def tearDown(self):
        T.project, T.tmux, T.load, T.pane_sids, T.team_folders = self.saved
        os.environ.clear(); os.environ.update(self.env)

    def left(self):
        return sorted(f for f in os.listdir(self.proj) if f.endswith(".jsonl"))


class Prune(Base):

    def test_keeps_last_three_of_each_role_and_their_folders(self):
        n, b = T.prune_sessions("p")
        self.assertEqual((n, b), (6, 6 * 150))
        self.assertEqual(self.left(), [sid(i) + ".jsonl" for i in (4, 5, 6, 14, 15, 16)])
        self.assertFalse(os.path.exists(os.path.join(self.proj, sid(1))))
        self.assertTrue(os.path.exists(os.path.join(self.proj, sid(6), "subagents")))

    def test_dry_removes_nothing(self):
        n, _ = T.prune_sessions("p", dry=True)
        self.assertEqual(n, 6)
        self.assertEqual(len(self.left()), 12)

    def test_one_a_pane_holds_or_written_lately_stays(self):
        self.live = sid(999) + "\n" + sid(1)
        now = time.time()
        os.utime(os.path.join(self.proj, sid(2) + ".jsonl"), (now, now))
        T.prune_sessions("p")
        self.assertIn(sid(1) + ".jsonl", self.left())
        self.assertIn(sid(2) + ".jsonl", self.left())
        self.assertNotIn(sid(3) + ".jsonl", self.left())

    def legacy(self, ages):
        """conversations titled p-dev the team never recorded, written `ages` seconds ago"""
        enc = os.path.join(self.home, ".claude", "projects", T.re.sub(r"[^A-Za-z0-9-]", "-", self.folder))
        os.makedirs(enc, exist_ok=True)
        for n, age in ages.items():
            p = os.path.join(enc, sid(n) + ".jsonl")
            open(p, "w").write('{"type":"custom-title","customTitle":"p-dev","sessionId":"x"}\n')
            os.utime(p, (time.time() - age, time.time() - age))
        return enc

    def test_old_conversation_before_sessions_tsv_is_found_by_its_name(self):
        enc = self.legacy({n: 90000 + n for n in (91, 92, 93, 94, 95)})
        open(os.path.join(enc, sid(99) + ".jsonl"), "w").write('{"customTitle":"other"}\n')
        T.prune_sessions("p")
        self.assertFalse(os.path.exists(os.path.join(enc, sid(95) + ".jsonl")))     # older than all recorded
        self.assertTrue(os.path.exists(os.path.join(enc, sid(99) + ".jsonl")))

    def test_unrecorded_newer_conversation_is_newest_not_oldest(self):
        # a stale record (a team that stopped writing it) and newer conversations it never saw: the newest stay
        # 멈춘 기록과 그것이 못 본 새 대화: 최신 것이 남는다
        enc = self.legacy({91: 4000, 92: 5000})
        T.prune_sessions("p")
        self.assertTrue(os.path.exists(os.path.join(enc, sid(91) + ".jsonl")))
        self.assertTrue(os.path.exists(os.path.join(enc, sid(92) + ".jsonl")))
        self.assertIn(sid(6) + ".jsonl", self.left())       # last recorded stays too

    def test_no_record_keeps_the_newest_by_last_write(self):
        # a team without sessions.tsv: its conversations found by name, the newest three by last write stay
        # sessions.tsv 가 없는 팀: 이름으로 찾은 대화 중 마지막으로 쓰인 세 개가 남는다
        os.remove(os.path.join(self.folder, ".hivemux", "sessions.tsv"))
        enc = self.legacy({n: 90000 + n for n in range(91, 97)})
        n, _ = T.prune_sessions("p")
        self.assertEqual(n, 3)
        self.assertEqual(sorted(f[:8] for f in os.listdir(enc)), ["00000091", "00000092", "00000093"])

    def test_unreadable_team_removes_nothing(self):
        T.load = lambda d: (_ for _ in ()).throw(OSError("unreadable"))
        self.assertEqual(T.prune_sessions("p"), (0, 0))
        self.assertEqual(len(self.left()), 12)

def log_rows(home_data):
    p = os.path.join(home_data, "hivemux", "deleted.log")
    return [l.rstrip("\n").split("\t") for l in open(p)] if os.path.exists(p) else []


class Protect(Base):
    """deleted.log and the conversations no pruner may remove / 삭제 기록과 지우면 안 되는 대화"""

    def data(self, name, text):
        p = os.path.join(os.environ["XDG_DATA_HOME"], "hivemux", name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").write(text)
        return p

    def test_each_removal_is_logged_before_it_goes(self):
        T.prune_sessions("p")
        rows = [r for r in log_rows(os.environ["XDG_DATA_HOME"]) if r[1] == "removed"]
        self.assertEqual(sorted(r[2] for r in rows), sorted(sid(i) for i in (1, 2, 3, 11, 12, 13)))
        r = next(r for r in rows if r[2] == sid(1))
        self.assertEqual(r[3], "150")
        self.assertIn("role dev", r[4])
        self.assertIn(sid(1) + ".jsonl", r[7])
        self.assertIn("pid=", r[6])

    def test_dry_run_logs_nothing(self):
        T.prune_sessions("p", dry=True)
        self.assertEqual(log_rows(os.environ["XDG_DATA_HOME"]), [])

    def test_no_tmux_server_or_no_marks_removes_nothing(self):
        for live in (None, "", "\n\n"):
            self.live = live
            self.assertEqual(T.prune_sessions("p"), (0, 0))
        self.assertEqual(len(self.left()), 12)
        self.assertEqual([r[1] for r in log_rows(os.environ["XDG_DATA_HOME"])], ["refused"] * 3)

    def test_to_be_resumed_or_handed_off_stays(self):
        today = time.strftime("%Y-%m-%d %H:%M:%S")
        self.data("panes.tsv", f"p:1.2\t{sid(1)}\t/x\t\t\n")
        self.data("offwork.tsv", f"%1\tp:2.2\t{sid(2)}\t/x\t1\tp/claude\n")
        self.data("panes.log", f"{today} resume p:3.2 -> {sid(3)} (/x)\n2020-01-01 00:00:00 resume p:4.2 -> {sid(11)} ()\n")
        self.data("resume.log", f"{today} blocked p:5.2: conversation {sid(12)} is held by process 1 that is in no pane\n")
        self.data("handoff/" + sid(13) + ".sdk", sid(14) + "\n")
        n, _ = T.prune_sessions("p")
        self.assertEqual(n, 1)                      # only sid(11): its restart line is years old
        for i in (1, 2, 3, 12, 13):
            self.assertIn(sid(i) + ".jsonl", self.left())
        self.assertNotIn(sid(11) + ".jsonl", self.left())
        kept = [r[2] for r in log_rows(os.environ["XDG_DATA_HOME"]) if r[1] == "kept"]
        self.assertEqual(sorted(kept), sorted(sid(i) for i in (1, 2, 3, 12, 13)))
        T.prune_sessions("p")                       # again: no second "kept" line / 다시: 두 번째 줄은 없다
        self.assertEqual(len([r for r in log_rows(os.environ["XDG_DATA_HOME"]) if r[1] == "kept"]), 5)

    def test_conversation_named_in_a_recent_handoff_note_stays(self):
        self.data("handoff/" + sid(13) + ".notes.md", f"built on {sid(11)} earlier\n")
        T.prune_sessions("p")
        self.assertIn(sid(11) + ".jsonl", self.left())

    def test_conversation_named_in_the_teams_own_handoff_note_stays(self):
        os.makedirs(os.path.join(self.folder, ".hivemux", "handoff"), exist_ok=True)
        open(os.path.join(self.folder, ".hivemux", "handoff", "core.md"), "w").write(f"predecessor {sid(11)}\n")
        T.prune_sessions("p")
        self.assertIn(sid(11) + ".jsonl", self.left())

    def test_protection_lapses_and_the_next_prune_removes_it(self):
        # kept while a pane holds it or it is to be resumed; once that ends, it goes like any other
        # 칸이 잡고 있거나 이어 갈 동안은 남고, 그것이 끝나면 다른 것처럼 지워진다
        self.live = sid(999) + "\n" + sid(1)
        sdk = self.data("handoff/" + sid(2) + ".sdk", "")
        T.prune_sessions("p")
        self.assertIn(sid(1) + ".jsonl", self.left())
        self.assertIn(sid(2) + ".jsonl", self.left())
        self.live = sid(999)                            # the pane moved on / 칸이 다른 대화로
        month = time.time() - 31 * 86400
        os.utime(sdk, (month, month))                   # the SDK continuation unused for a month / 한 달 안 씀
        T.prune_sessions("p")
        self.assertNotIn(sid(1) + ".jsonl", self.left())
        self.assertNotIn(sid(2) + ".jsonl", self.left())
        acts = [(r[1], r[2]) for r in log_rows(os.environ["XDG_DATA_HOME"]) if r[2] in (sid(1), sid(2))]
        self.assertEqual(sorted(acts), sorted([("kept", sid(1)), ("kept", sid(2)), ("removed", sid(1)), ("removed", sid(2))]))

    def test_unreadable_list_removes_nothing(self):
        p = self.data("panes.tsv", "x")
        os.chmod(p, 0)
        self.addCleanup(os.chmod, p, 0o644)
        if os.access(p, os.R_OK):
            self.skipTest("root reads anything")
        self.assertEqual(T.prune_sessions("p"), (0, 0))

    def test_another_teams_last_conversation_stays(self):
        other = os.path.join(self.d, "other", ".hivemux")
        os.makedirs(other)
        open(os.path.join(other, "sessions.tsv"), "w").write(f"lead\t{sid(12)}\nlead\t{sid(2)}\n")
        T.team_folders = lambda: {self.folder, os.path.dirname(other)}
        T.prune_sessions("p")
        self.assertIn(sid(2) + ".jsonl", self.left())
        self.assertNotIn(sid(12) + ".jsonl", self.left())

    def test_12_17_restart_replay(self):
        # the nine conversations found gone 12-17 10:40 (who removed them is not known), as they stood: tmux
        # restarted with marks lost, their Claudes outside any pane / 12-17 10:40 에 없던 아홉 대화 (누가 지웠는지 모름)
        lost = ["1cc52f39-a347-4f07-b575-c7463a8800f5", "0a4c5ada-6f55-4aa7-86e4-6460a7c4ac84",
                "0a13300a-c819-49f1-989e-c689509bff81", "16882a67-0813-4d19-9ece-d894840e72a8",
                "7e7f1076-f4d9-40d5-945a-7f8842fa29dd", "a148b235-73b3-4d01-b747-f62d3da905c0",
                "005807fe-adf2-4dc2-bb20-d26c0cc112a4", "e981f963-004d-4786-91a3-fcc9b3a8b5f8",
                "1c72fd63-c8bf-4d33-92a1-30b32349d139"]
        old = time.time() - 2 * 86400
        with open(os.path.join(self.folder, ".hivemux", "sessions.tsv"), "w") as f:
            for i, s in enumerate(lost):
                f.write(f"dev\t{s}\n")
                p = os.path.join(self.proj, s + ".jsonl")
                open(p, "w").write("x")
                os.utime(p, (old, old))
                f.write(f"dev\t{sid(100 + i)}\n")           # pushed out of the last three by newer starts
        today = time.strftime("%Y-%m-%d %H:%M:%S")
        self.data("resume.log", "".join(f"{today} blocked x:{i}.2: conversation {s} is held by process 1 that is in no pane\n"
                                        for i, s in enumerate(lost)))
        for live in ("", None):                   # marks lost / no server: nothing at all goes
            self.live = live
            self.assertEqual(T.prune_sessions("p"), (0, 0))
        self.live = sid(999)                      # marks back on other panes: the nine are still to be resumed
        T.prune_sessions("p")
        for s in lost:
            self.assertIn(s + ".jsonl", self.left())


if __name__ == "__main__":
    unittest.main()
