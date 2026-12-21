import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib, os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Notice(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.environ["XDG_DATA_HOME"] = self.d
        sys.path.insert(0, os.path.join(ROOT, "bin"))
        import hivemux_notice
        self.m = importlib.reload(hivemux_notice)
        self.proj = os.path.realpath(tempfile.mkdtemp())

    def test_put_load_clear(self):
        self.assertTrue(self.m.put("autopilot", self.proj, "deploy now?", ask=True))
        self.assertTrue(self.m.put("other", self.proj, "built"))
        got = self.m.load()[self.proj]
        self.assertTrue(got["ask"])
        self.assertEqual(sorted(got["from"]), ["autopilot", "other"])
        self.assertTrue(self.m.clear("autopilot", self.proj))
        got = self.m.load()[self.proj]
        self.assertFalse(got["ask"])
        self.assertEqual(got["from"], ["other"])

    def test_bad_input_and_unknown_keys(self):
        self.assertFalse(self.m.put("Bad Name", self.proj))
        self.assertFalse(self.m.put("autopilot", "relative/path"))
        os.makedirs(self.m.DIR, exist_ok=True)
        with open(os.path.join(self.m.DIR, "x.json"), "w") as f:
            f.write('{"%s": {"at": %s, "ask": true, "future": [1]}, "bad": 3}' % (self.proj, __import__("time").time()))
        self.assertTrue(self.m.load()[self.proj]["ask"])

    def test_cli_works_without_a_sidebar(self):
        env = dict(os.environ, XDG_DATA_HOME=self.d, TMUX="", PATH="/usr/bin:/bin")
        r = subprocess.run([os.path.join(ROOT, "bin", "hivemux-notice"), "autopilot", self.proj, "--ask", "--text", "hi"], env=env, capture_output=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(self.proj, self.m.load())
        r = subprocess.run([os.path.join(ROOT, "bin", "hivemux-notice"), "autopilot", self.proj, "--clear"], env=env, capture_output=True, timeout=30)
        self.assertEqual(r.returncode, 0)
        self.assertNotIn(self.proj, self.m.load())

    def test_mark_is_short_and_unknown_options_are_ignored(self):
        env = dict(os.environ, XDG_DATA_HOME=self.d, TMUX="", PATH="/usr/bin:/bin")
        cli = os.path.join(ROOT, "bin", "hivemux-notice")
        r = subprocess.run([cli, "autopilot", self.proj, "--ask", "--future", "--mark", "한국", "--label", "오토파일럿", "--text", "hi"], env=env, capture_output=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = self.m.load()[self.proj]
        self.assertEqual((o["mark"], o["ask"], o["text"], o["label"]), ("한", True, "hi", "오토파일럿"))      # a Korean letter is 2 columns wide: nothing after it
        self.m.put("autopilot", self.proj, "x", True)
        self.assertEqual(self.m.load()[self.proj]["mark"], "")


if __name__ == "__main__":
    unittest.main()
