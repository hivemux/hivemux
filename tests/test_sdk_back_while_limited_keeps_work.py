import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")


class FakeAccounts:
    """sub-main is limited (falls back to key-a) until `limited` is cleared"""

    def __init__(self):
        self.limited = True

    def resolve(self, proj):
        return "sub-main"

    def api_key(self, acc):
        return acc.startswith("key")

    def effective(self, acc, _model, proj):
        return "key-a" if self.limited else acc


class SdkBackWhileLimitedTest(unittest.TestCase):
    def test_no_way_back_while_limited_and_work_kept_if_unanswered(self):
        saved_path, saved_mods, saved_env = list(sys.path), set(sys.modules), dict(os.environ)
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["XDG_DATA_HOME"] = tmp
            os.environ["HIVEMUX_SDK_ACCOUNT"] = "sub-main"
            os.environ["HIVEMUX_SDK_PROJECT"] = "proj"
            sys.path.insert(0, BIN)
            try:
                loader = importlib.machinery.SourceFileLoader("sdk_back_test", os.path.join(BIN, "hivemux-sdk"))
                sdk = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
                loader.exec_module(sdk)
                fake = FakeAccounts()
                sdk.account_module = lambda: fake
                # still limited: the pane must stay on the API conversation
                self.assertFalse(sdk.can_go_back())
                fake.limited = False
                self.assertTrue(sdk.can_go_back())

                # went back, Claude Code could not answer (no reply in its transcript): nothing of the API work goes
                hand = os.path.join(tmp, "handoff")
                os.makedirs(hand)
                sdk.HANDOFF = hand
                sid = "abc"
                keep = [os.path.join(hand, f"{sid}.sdk"), os.path.join(hand, f"{sid}.back.md"),
                        os.path.join(hand, f"{sid}.wrap.md")]
                for p in keep:
                    with open(p, "w") as f:
                        f.write("x")
                open(sdk.pending_file(sid), "w").close()
                sdk.settle(sid)
                for p in keep:
                    self.assertTrue(os.path.exists(p), p)
                self.assertFalse(os.path.exists(sdk.pending_file(sid)))
            finally:
                sys.path[:] = saved_path
                os.environ.clear()
                os.environ.update(saved_env)
                for k in set(sys.modules) - saved_mods:
                    del sys.modules[k]


if __name__ == "__main__":
    unittest.main()
