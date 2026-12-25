"""'hivemux team ask --help' / '-h' print usage and post nothing; a question whose first word is an unknown option is refused."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import contextlib, importlib.machinery, importlib.util, io, os, sys, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_ah", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_team_ah", loader))
loader.exec_module(team)


class AskHelp(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.saved = team.project
        team.project = lambda s: self.calls.append(s) or (_ for _ in ()).throw(AssertionError("posted"))
        self.addCleanup(lambda: setattr(team, "project", self.saved))

    def test_help_prints_usage_and_posts_nothing(self):
        for flag in ("--help", "-h"):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                team.ask_cmd("s", [flag])
            self.assertIn("hivemux team ask", out.getvalue())
            for opt in ("--update <id>", "--changed", "--withdraw <id>", "--checked <id>"):
                self.assertIn(opt, out.getvalue())
        self.assertEqual(self.calls, [])

    def test_unknown_option_first_is_refused(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                team.ask_cmd("s", ["--halp"])
        self.assertEqual(self.calls, [])

    def test_usage_shows_update_takes_the_question_and_empty_update_says_so(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            team.ask_cmd("s", ["--help"])
        self.assertTrue(any("--update <id>" in l and "<question>" in l for l in out.getvalue().splitlines()))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                team.ask_cmd("s", ["--update", "x", "--changed", "y"])
        self.assertIn("new question text", err.getvalue())
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
