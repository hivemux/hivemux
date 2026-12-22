"""Every test module imports the tests package, so the tmux and runner guards also hold when a file runs alone."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import glob, os, unittest


class Guard(unittest.TestCase):
    def test_every_test_module_imports_tests(self):
        here = os.path.dirname(os.path.abspath(__file__))
        bare = [os.path.basename(p) for p in sorted(glob.glob(os.path.join(here, "test_*.py")))
                if not any(l.rstrip().startswith("import tests") or "; import tests" in l for l in open(p, encoding="utf-8"))]
        self.assertEqual(bare, [])


if __name__ == "__main__":
    unittest.main()
