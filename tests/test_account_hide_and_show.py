import importlib.machinery
import importlib.util
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "..", "bin", "hivemux-account")


def load(home):
    keys = ("HOME", "XDG_DATA_HOME")
    old = {k: os.environ.get(k) for k in keys}
    os.environ["HOME"] = home
    os.environ["XDG_DATA_HOME"] = os.path.join(home, "data")
    try:
        loader = importlib.machinery.SourceFileLoader("hivemux_account_hide_t", PATH)
        spec = importlib.util.spec_from_loader("hivemux_account_hide_t", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        return mod
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


class AccountHideTest(unittest.TestCase):
    def test_hide_and_show_a_claude_account_and_a_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            mod = load(tmp)
            os.makedirs(os.path.join(mod.ACCOUNTS, "work"))
            calls = []
            mod.running = lambda where: []
            mod.rc_panes = lambda panes, on: calls.append((list(panes), on)) or 0

            mod.hide("work", True)
            mod.hide_project("proj-a", True)
            self.assertEqual(mod.hidden(), {"work"})
            self.assertEqual(mod.hidden(mod.HIDDEN_PROJECTS), {"proj-a"})
            with open(mod.HIDDEN) as f:
                self.assertEqual(f.read(), "work\n")

            mod.hide("work", False)
            mod.hide_project("proj-a", False)
            self.assertEqual(mod.hidden(), set())
            self.assertEqual(mod.hidden(mod.HIDDEN_PROJECTS), set())
            # hiding disconnects Remote Control (on=False), showing connects it again (on=True)
            self.assertEqual([c[1] for c in calls], [False, False, True, True])

    def test_hide_unknown_account_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            mod = load(tmp)
            with self.assertRaises(SystemExit):
                mod.hide("nope", True)
            self.assertEqual(mod.hidden(), set())


if __name__ == "__main__":
    unittest.main()
