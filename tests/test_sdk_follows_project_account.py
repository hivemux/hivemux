import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")


class FakeAccounts:
    def __init__(self, now):
        self.now = now

    def resolve(self, proj):
        return self.now

    def api_key(self, acc):
        return acc.startswith("key")

    def effective(self, acc, _model, proj):
        return acc


class SdkFollowsProjectAccountTest(unittest.TestCase):
    def test_wanted_key_follows_account_chosen_meanwhile(self):
        saved_path, saved_mods, saved_env = list(sys.path), set(sys.modules), dict(os.environ)
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["XDG_DATA_HOME"] = tmp
            os.environ["HIVEMUX_SDK_ACCOUNT"] = "key-first"
            os.environ["HIVEMUX_SDK_PROJECT"] = "proj"
            sys.path.insert(0, BIN)
            try:
                loader = importlib.machinery.SourceFileLoader("sdk_follow_test", os.path.join(BIN, "hivemux-sdk"))
                sdk = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
                loader.exec_module(sdk)
                fake = FakeAccounts("key-second")
                sdk.account_module = lambda: fake
                # the project was set to another API key after the terminal started
                self.assertEqual(sdk.wanted_key(), "key-second")
                # and then to a subscription: no key wanted, it can go back
                fake.now = "sub-main"
                self.assertEqual(sdk.wanted_key(), "")
            finally:
                sys.path[:] = saved_path
                os.environ.clear()
                os.environ.update(saved_env)
                for k in set(sys.modules) - saved_mods:
                    del sys.modules[k]


if __name__ == "__main__":
    unittest.main()
