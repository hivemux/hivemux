"""The early-move notice (and shift.log) named the triggering pane's fallback ("shared") for every project; each
project moves to its own."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import tempfile
import unittest

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "hivemux-account")


def load(home):
    old = os.environ.get("HOME")
    os.environ["HOME"] = home
    try:
        loader = importlib.machinery.SourceFileLoader("hivemux_account_notice", PATH)
        spec = importlib.util.spec_from_loader("hivemux_account_notice", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        return mod
    finally:
        if old is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = old


class MoveTargets(unittest.TestCase):
    def test_each_project_own_fallback_is_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = load(tmp)
            own = {"wooriga": "shinjb-api", "hivemux": "shared"}
            m.fallback = lambda sess=None: own.get(sess)
            moving = [("%1", "wooriga"), ("%2", "hivemux"), ("%3", "wooriga")]
            self.assertEqual(m.move_targets(moving, "shared"), "shared, shinjb-api")

    def test_falls_back_to_the_given_one_when_none_known(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = load(tmp)
            m.fallback = lambda sess=None: None
            self.assertEqual(m.move_targets([("%1", "x")], "shared"), "shared")


if __name__ == "__main__":
    unittest.main()
