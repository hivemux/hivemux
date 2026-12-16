"""Add a second Claude account, switch to it for all projects, then for one project only: the choice is saved and read back,
and each switch asks for the running Claudes to restart (same conversation)."""
import importlib.machinery
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)


class AccountSwitchAllOrOne(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        saved = dict(os.environ)
        os.environ["XDG_DATA_HOME"] = self.d
        os.environ["HOME"] = self.d
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        l = importlib.machinery.SourceFileLoader("hmacc_sw", os.path.join(BIN, "hivemux-account"))
        self.A = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmacc_sw", l))
        l.exec_module(self.A)
        self.restarts = 0
        self.A.env = lambda: None                 # no tmux here
        self.A.restart = self._restart

    def _restart(self, now=True):
        self.restarts += 1
        return 0

    def test_add_then_switch_for_all_and_for_one_project(self):
        A = self.A
        self.assertEqual(A.names(), [])
        self.assertEqual(A.resolve("proj-a"), "default")
        A.prepare("work")                          # what `add` does before the browser login
        self.assertEqual(A.names(), ["work"])
        self.assertTrue(os.path.isdir(A.config_dir("work")))

        A.use("work")                              # all projects
        self.assertEqual(A.chosen(), ("work", {}))
        self.assertEqual(A.resolve("proj-a"), "work")
        self.assertEqual(A.resolve("proj-b"), "work")

        A.use("default", "proj-b")                 # one project goes back
        self.assertEqual(A.resolve("proj-a"), "work")
        self.assertEqual(A.resolve("proj-b"), "default")
        self.assertEqual(A.chosen(), ("work", {"proj-b": "default"}))

        A.use("all", "proj-b")                     # follows all projects again
        self.assertEqual(A.resolve("proj-b"), "work")
        self.assertEqual(self.restarts, 3)

    def test_unknown_account_is_refused_and_nothing_changes(self):
        with self.assertRaises(SystemExit):
            self.A.use("nobody")
        self.assertEqual(self.A.chosen(), ("default", {}))
        self.assertEqual(self.restarts, 0)


if __name__ == "__main__":
    unittest.main()
