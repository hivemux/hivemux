"""hivemux ps --mine: a pane id the live server does not have fails loudly like no pane; --help; a header row."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import contextlib, io, sys, unittest
from unittest import mock
from tests.test_reap_servers import load


class PsMine(unittest.TestCase):
    def run_ps(self, args, pane, seen, rows=()):
        m = load()
        m.ps_rows = lambda: list(rows)
        import hivemux_ident
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(hivemux_ident, "my_pane", return_value=pane), \
             mock.patch.object(m.subprocess, "run", return_value=mock.Mock(stdout=seen)), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = m.ps_cmd(args)
        return rc, out.getvalue(), err.getvalue()

    def test_a_pane_the_server_does_not_have_fails_loudly(self):
        rc, out, err = self.run_ps(["--mine"], "%99999", "")
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("pane unknown", err)

    def test_a_live_pane_lists_only_its_own(self):
        rows = [{"pane": "%1", "pid": 5, "ports": [], "team": "t", "role": "r", "agent": "", "agent_ended": False, "kept": False,
                 "connections": 0, "starter_alive": True, "age": 60, "cwd": "/x", "cmd": "c"}]
        rc, out, _ = self.run_ps(["--mine"], "%1", "%1\n", rows)
        self.assertEqual(rc, 0)
        self.assertTrue(out.startswith("    PID"), out)
        self.assertIn("t/r", out)

    def test_help_and_unknown_option(self):
        rc, out, _ = self.run_ps(["--help"], "", "", [{"x": 1}])
        self.assertEqual(rc, 0)
        self.assertIn("hivemux ps", out)
        rc, out, err = self.run_ps(["--bogus"], "", "")
        self.assertEqual((rc, out), (2, ""))


if __name__ == "__main__":
    unittest.main()
