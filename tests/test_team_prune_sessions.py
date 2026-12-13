import shutil
import importlib.machinery, importlib.util, os, sys, tempfile, time, unittest
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_p", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_p", l)); l.exec_module(T)


def sid(n):
    return "%08d-0000-0000-0000-000000000000" % n


class Prune(unittest.TestCase):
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
        self.saved = (T.project, T.tmux, T.load)
        T.project = lambda s: (s, self.folder)
        T.load = lambda d: {}
        self.live = ""
        T.tmux = lambda *a: self.live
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
        T.project, T.tmux, T.load = self.saved
        os.environ.clear(); os.environ.update(self.env)

    def left(self):
        return sorted(f for f in os.listdir(self.proj) if f.endswith(".jsonl"))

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
        self.live = sid(1)
        now = time.time()
        os.utime(os.path.join(self.proj, sid(2) + ".jsonl"), (now, now))
        T.prune_sessions("p")
        self.assertIn(sid(1) + ".jsonl", self.left())
        self.assertIn(sid(2) + ".jsonl", self.left())
        self.assertNotIn(sid(3) + ".jsonl", self.left())

    def test_old_conversation_before_sessions_tsv_is_found_by_its_name(self):
        T.load = lambda d: {"role": [{"id": "dev"}, {"id": "qa"}]}
        T.shutil.rmtree(self.proj)
        open(os.path.join(self.folder, ".hivemux", "sessions.tsv"), "w").close()
        enc = os.path.join(self.home, ".claude", "projects", T.re.sub(r"[^A-Za-z0-9-]", "-", self.folder))
        os.makedirs(enc)
        self.proj = enc
        for n in (91, 92, 93, 94, 95):
            p = os.path.join(enc, sid(n) + ".jsonl")
            open(p, "w").write('{"type":"custom-title","customTitle":"p-dev","sessionId":"x"}\n')
            os.utime(p, (time.time() - 9000 - n, time.time() - 9000 - n))
        open(os.path.join(enc, sid(99) + ".jsonl"), "w").write('{"customTitle":"other"}\n')
        n, _ = T.prune_sessions("p", dry=True)
        self.assertEqual(n, 2)       # five older "p-dev" conversations, the last three kept
        self.assertTrue(os.path.exists(os.path.join(enc, sid(99) + ".jsonl")))


if __name__ == "__main__":
    unittest.main()
