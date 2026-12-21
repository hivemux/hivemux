"""A role whose turn is over while a test it started still runs (also sent off with nohup) shows "test" (테스트 기다림),
not resting; a server it left running does not count, nor a pane still working. Fake ps on PATH."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, sys, tempfile, unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
import hivemux_testing
l = importlib.machinery.SourceFileLoader("hmteam_ts", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_ts", l)); l.exec_module(T)

PS = r"""#!/bin/sh
case "$*" in
  *-axo*) printf '%s\n' \
    '  101 /usr/bin/python3 -m unittest discover -s tests -t .' \
    '  102 node server.js' \
    '  103 npm test' \
    '  104 /bin/zsh -c cd x && npm run test:e2e' \
    '  105 npx jest --watch' \
    '  106 npx vitest watch' ;;
  *-wwE*) for pid in $(echo "$5" | tr ',' ' '); do case $pid in
      101) echo '/usr/bin/python3 -m unittest discover PATH=/bin TMUX_PANE=%1 HOME=/h' ;;
      103) echo 'npm test TMUX_PANE=%3' ;;
      104) echo '/bin/zsh -c cd x && npm run test:e2e TMUX_PANE=%4' ;;
      105) echo 'npx jest --watch TMUX_PANE=%5' ;;
      106) echo 'npx vitest watch TMUX_PANE=%2' ;;
    esac; done ;;
esac
"""


class TestState(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "ps"), "w") as f:
            f.write(PS)
        os.chmod(os.path.join(d, "ps"), 0o755)
        p = mock.patch.dict(os.environ, {"PATH": d + ":/usr/bin:/bin"})
        p.start()
        self.addCleanup(p.stop)

    def test_idle_pane_with_a_test_is_test(self):
        rows = [{"pane": "%1", "state": "idle"}, {"pane": "%2", "state": "idle"}, {"pane": "%3", "state": "run"},
                {"pane": "%4", "state": "shell"}, {"pane": "%5", "state": "done"}]
        got = {p["pane"]: p["state"] for p in T.testing(rows)}
        self.assertEqual(got, {"%1": "test", "%2": "idle", "%3": "run", "%4": "test", "%5": "done"})

    def test_what_counts_as_a_test(self):
        yes = ["python3 -m pytest -q", "npm test", "npm run test:unit", "npx vitest run", "cargo test", "go test ./...", "./gradlew test", "make check"]
        no = ["node server.js", "python3 -m http.server", "vim tests/test_x.py", "hivemux-office serve"]
        for c in yes:
            self.assertTrue(hivemux_testing.TEST_CMD.search(c), c)
        for c in no:
            self.assertFalse(hivemux_testing.TEST_CMD.search(c), c)

    def test_screens_know_the_state(self):
        root = os.path.dirname(BIN)
        self.assertIn("test: ['테스트 기다림', 'On a test']", open(os.path.join(root, "share", "office", "team.html")).read())
        self.assertIn("test: tr('테스트 기다림', 'on a test')", open(os.path.join(root, "share", "office", "building.js")).read())
        self.assertIn('"test": tr("테스트 기다림", "waiting on a test")', open(os.path.join(BIN, "hivemux-team")).read())


if __name__ == "__main__":
    unittest.main()
