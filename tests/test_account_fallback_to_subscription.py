"""At a usage limit Claudes can go on with another subscription (a login account), not only an API key account; a fallback that is at its
limit too is no way out."""
import importlib.machinery, importlib.util, os, shutil, sys, tempfile, time, unittest

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)


class FallbackToSubscription(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.env = dict(os.environ)
        os.environ["XDG_DATA_HOME"] = self.d
        os.environ["HOME"] = self.d
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(self.env)))
        for n in ("shared", "other-api"):
            os.makedirs(os.path.join(self.d, "hivemux", "accounts", n))
        with open(os.path.join(self.d, "hivemux", "accounts", "other-api", "api-key"), "w") as f:
            f.write("sk-test-1234")
        l = importlib.machinery.SourceFileLoader("hmacc_f", os.path.join(BIN, "hivemux-account"))
        self.A = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmacc_f", l)); l.exec_module(self.A)

    def test_a_login_account_can_be_the_fallback(self):
        self.A.set_fallback("shared")
        self.assertEqual(self.A.fallback(), "shared")
        self.A.set_fallback("other-api")
        self.assertEqual(self.A.fallback(), "other-api")

    def test_an_unknown_account_is_not(self):
        self.A.set_fallback("nobody")
        self.assertEqual(self.A.fallback(), "")

    def test_effective_goes_to_the_fallback_only_when_it_is_free(self):
        self.A.set_fallback("shared")
        until = int(time.time()) + 3600
        self.assertEqual(self.A.effective("default", {"default": until}), "shared")
        self.assertEqual(self.A.effective("default", {"default": until, "shared": until}), "default")
        self.assertEqual(self.A.effective("shared", {"shared": until}), "shared")     # itself: nowhere to go
        self.assertEqual(self.A.effective("default", {}), "default")


if __name__ == "__main__":
    unittest.main()
