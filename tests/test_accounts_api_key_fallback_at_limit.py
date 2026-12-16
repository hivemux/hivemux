"""When a subscription hits its usage limit, Claudes go on with the API key account chosen as the fallback."""
import importlib.machinery, importlib.util, os, shutil, sys, tempfile, time, unittest

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)


class ApiKeyFallbackAtLimit(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        os.environ["XDG_DATA_HOME"] = self.d
        os.environ["HOME"] = self.d
        os.makedirs(os.path.join(self.d, "hivemux", "accounts", "sub"))
        os.makedirs(os.path.join(self.d, "hivemux", "accounts", "key"))
        with open(os.path.join(self.d, "hivemux", "accounts", "key", "api-key"), "w") as f:
            f.write("sk-test-1234")
        l = importlib.machinery.SourceFileLoader("hmacc_apikey", os.path.join(BIN, "hivemux-account"))
        self.A = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmacc_apikey", l))
        l.exec_module(self.A)

    def test_subscription_at_limit_goes_on_with_the_api_key(self):
        self.assertTrue(self.A.api_key("key"))
        self.A.set_fallback("key")
        self.assertEqual(self.A.fallback(), "key")
        until = int(time.time()) + 3600
        self.assertEqual(self.A.effective("sub", {"sub": until}), "key")      # limit hit: on the API key
        self.assertEqual(self.A.effective("sub", {}), "sub")                  # no limit: stays on the subscription
        self.A.set_fallback("off")
        self.assertEqual(self.A.effective("sub", {"sub": until}), "sub")      # no fallback set: nowhere to go


if __name__ == "__main__":
    unittest.main()
