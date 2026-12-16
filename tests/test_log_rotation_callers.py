import importlib.machinery, importlib.util, os, sys, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)


def load(name):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, os.path.join(BIN, name)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class CleanupLogRotates(unittest.TestCase):
    def test_cleanup_log_turns_over_past_1mb(self):
        wt = load("hivemux-worktree")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, ".hivemux", "cleanup.log")
            os.makedirs(os.path.dirname(p))
            with open(p, "w") as f:
                f.write("x" * (1 << 20 | 1))
            wt.log(d, "new line")
            self.assertTrue(os.path.exists(p + ".1"))
            self.assertLess(os.path.getsize(p), 1000)
            self.assertIn("new line", open(p).read())


if __name__ == "__main__":
    unittest.main()
