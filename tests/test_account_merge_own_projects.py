import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "..", "bin", "hivemux-account")


def load(home):
    old = os.environ.get("HOME")
    os.environ["HOME"] = home
    try:
        loader = importlib.machinery.SourceFileLoader("hivemux_account_t", PATH)
        spec = importlib.util.spec_from_loader("hivemux_account_t", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        return mod
    finally:
        if old is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = old


class AccountOwnProjectsTest(unittest.TestCase):
    def test_own_projects_folder_is_merged_and_linked(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            shared = os.path.join(home, ".claude", "projects", "-proj")
            os.makedirs(shared)
            with open(os.path.join(shared, "a.jsonl"), "w") as f:
                f.write('{"n":1}\n')
            acct = os.path.join(tmp, "acct")
            own = os.path.join(acct, "projects", "-proj")
            os.makedirs(own)
            with open(os.path.join(own, "b.jsonl"), "w") as f:
                f.write('{"n":2}\n')
            with open(os.path.join(own, "a.jsonl"), "w") as f:
                f.write('{"n":3}\n')
            mod = load(home)
            mod.link_shared(acct)
            link = os.path.join(acct, "projects")
            self.assertTrue(os.path.islink(link))
            self.assertEqual(os.path.realpath(link), os.path.realpath(os.path.join(home, ".claude", "projects")))
            self.assertTrue(os.path.exists(os.path.join(shared, "b.jsonl")))
            with open(os.path.join(shared, "a.jsonl")) as f:
                self.assertEqual(f.read(), '{"n":1}\n{"n":3}\n')


if __name__ == "__main__":
    unittest.main()
