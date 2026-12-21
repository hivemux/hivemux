import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import time
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")


class FakeAccounts:
    """A subscription account that is still at its limit: effective() falls back to an API key."""

    def resolve(self, proj):
        return "sub"

    def api_key(self, acc):
        return acc.startswith("key")

    def effective(self, acc, _model, proj):
        return "key-fallback"


class BackKeepsApiWorkWhileLimitedTest(unittest.TestCase):
    def load(self, tmp):
        os.environ["XDG_DATA_HOME"] = tmp
        os.environ["CLAUDE_CONFIG_DIR"] = os.path.join(tmp, "cc")
        os.environ["HOME"] = tmp
        os.environ["HIVEMUX_SDK_ACCOUNT"] = "sub"
        os.environ["HIVEMUX_SDK_PROJECT"] = "proj"
        sys.path.insert(0, BIN)
        loader = importlib.machinery.SourceFileLoader("sdk_back_test", os.path.join(BIN, "hivemux-sdk"))
        sdk = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(sdk)
        return sdk

    def files(self, sdk, sid):
        os.makedirs(sdk.HANDOFF, exist_ok=True)
        paths = [sdk.sdk_file(sid), os.path.join(sdk.HANDOFF, f"{sid}.back.md"),
                 os.path.join(sdk.HANDOFF, f"{sid}.wrap.md")]
        for p in paths:
            with open(p, "w") as f:
                f.write("work done through the API\n")
        with open(sdk.pending_file(sid), "w") as f:
            f.write("")
        past = time.time() - 100
        os.utime(sdk.pending_file(sid), (past, past))
        return paths

    def transcript(self, tmp, sid, error):
        d = os.path.join(tmp, "cc", "projects", "p")
        os.makedirs(d, exist_ok=True)
        msg = {"type": "assistant", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "message": {"model": "<synthetic>" if error else "claude-x"}}
        if error:
            msg["isApiErrorMessage"] = True
        with open(os.path.join(d, f"{sid}.jsonl"), "w") as f:
            f.write(json.dumps(msg) + "\n")

    def isolated(self, fn):
        saved_path, saved_mods, saved_env = list(sys.path), set(sys.modules), dict(os.environ)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                return fn(tmp)
        finally:
            sys.path[:] = saved_path
            for m in set(sys.modules) - saved_mods:
                del sys.modules[m]
            os.environ.clear()
            os.environ.update(saved_env)

    def run_case(self, error):
        def go(tmp):
            sdk = self.load(tmp)
            sid = "abc123"
            paths = self.files(sdk, sid)
            self.transcript(tmp, sid, error)
            sdk.settle(sid)
            return [os.path.exists(p) for p in paths], os.path.exists(sdk.pending_file(sid))
        return self.isolated(go)

    def test_limited_subscription_does_not_go_back(self):
        def go(tmp):
            sdk = self.load(tmp)
            sdk.account_module = lambda: FakeAccounts()
            self.assertFalse(sdk.can_go_back())
        self.isolated(go)

    def test_limit_error_after_going_back_keeps_api_conversation(self):
        exist, pending = self.run_case(error=True)
        self.assertEqual(exist, [True, True, True])
        self.assertFalse(pending)

    def test_answer_after_going_back_finishes_api_conversation(self):
        exist, _ = self.run_case(error=False)
        self.assertEqual(exist, [False, False, False])


if __name__ == "__main__":
    unittest.main()
