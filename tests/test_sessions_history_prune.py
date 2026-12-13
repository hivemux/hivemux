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


if __name__ == "__main__":
    unittest.main()
