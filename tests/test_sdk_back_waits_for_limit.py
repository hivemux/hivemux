import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")


class FakeAccounts:
    """sub-main is the project's subscription; while limited it is continued on key-fb"""

    def __init__(self, limited):
        self.limited = limited

    def resolve(self, proj):
        return "sub-main"

    def api_key(self, acc):
        return acc.startswith("key")

    def effective(self, acc, _model, proj):
        return "key-fb" if self.limited and acc == "sub-main" else acc


class BackWaitsForLimitTest(unittest.TestCase):
    def test_no_way_back_while_subscription_limited(self):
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
                fake = FakeAccounts(limited=True)
                sdk.account_module = lambda: fake
                # still limited: going back to Claude Code would drop the API conversation
                self.assertFalse(sdk.can_go_back())
                # the limit is over: it may go back
                fake.limited = False
                self.assertTrue(sdk.can_go_back())
            finally:
                sys.path[:] = saved_path
                os.environ.clear()
                os.environ.update(saved_env)
                for k in set(sys.modules) - saved_mods:
                    del sys.modules[k]


if __name__ == "__main__":
    unittest.main()
