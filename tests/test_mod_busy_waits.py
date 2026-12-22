"""A mod pane that is busy keeps the message in its file (exit 2); type_in then does not type it."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(os.path.dirname(HERE), "bin")


def load():
    if BIN not in __import__('sys').path:
        __import__('sys').path.insert(0, BIN)
    loader = importlib.machinery.SourceFileLoader("hivemux_mod", os.path.join(BIN, "hivemux-mod"))
    spec = importlib.util.spec_from_loader("hivemux_mod", loader)
    m = importlib.util.module_from_spec(spec)
    loader.exec_module(m)
    return m


class ModBusy(unittest.TestCase):
    def test_busy_stays_in_file(self):
        m = load()
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_DATA_HOME": d}):
            box = os.path.join(d, "hivemux", "mod")
            os.makedirs(box)
            open(os.path.join(box, "77-9.do.why"), "w").write("busy")
            with mock.patch.object(m, "has_mod", return_value=True), mock.patch.object(m, "server_pid", return_value="77"):
                self.assertIsNone(m.send("%9", "[m1] hi"))
            self.assertTrue(os.path.exists(os.path.join(box, "77-9.do")))

    def test_type_in_does_not_type_when_waiting(self):
        import sys
        sys.path.insert(0, BIN)
        import hivemux_type as t
        run = mock.Mock(return_value=mock.Mock(returncode=2))
        with mock.patch.object(t.subprocess, "run", run), mock.patch.object(t, "mark_typed"), \
                mock.patch.object(t, "send") as typed:
            self.assertFalse(t.type_in("%9", "[m1] hi"))
            typed.assert_not_called()


class StaleCaller(unittest.TestCase):
    """A shell that outlived its tmux server must not send or type to a pane id: after a restart it is another team's"""
    def test_stale_shell_is_refused_and_type_in_does_not_type(self):
        import subprocess, sys
        sys.path.insert(0, BIN)
        import hivemux_type as t
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "tmux")
            open(fake, "w").write("#!/bin/sh\necho 222\n")
            os.chmod(fake, 0o755)
            env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"], TMUX="/x,111,0", XDG_DATA_HOME=d)
            r = subprocess.run([sys.executable, os.path.join(BIN, "hivemux-mod"), "send", "%9", "hi"], env=env,
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 3)
            self.assertIn("not sent", r.stderr)
            self.assertFalse(os.path.exists(os.path.join(d, "hivemux")))
            with mock.patch.dict(os.environ, {"TMUX": "/x,111,0"}), \
                    mock.patch.object(t.hivemux_ident, "_TMUX", fake), mock.patch.object(t, "mark_typed") as mk, \
                    mock.patch.object(t, "send") as typed:
                self.assertFalse(t.type_in("%9", "hi"))
                typed.assert_not_called()
                mk.assert_not_called()


class RestartBox(unittest.TestCase):
    def test_a_box_of_an_earlier_server_is_dropped_and_never_shared(self):
        m = load()
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_DATA_HOME": d}):
            box = os.path.join(d, "hivemux", "mod")
            os.makedirs(box)
            for n in ("9.do", "55-9.do", "55-9.do.why"):
                open(os.path.join(box, n), "w").write("{}")
            with mock.patch.object(m, "has_mod", return_value=True), mock.patch.object(m, "server_pid", return_value="77"), \
                    mock.patch.object(m.time, "sleep"):
                m.send("%9", "[m3] x")
            self.assertEqual([n for n in os.listdir(box) if not n.startswith("77-")], [])

    def test_unknown_server_is_not_sent(self):
        m = load()
        with mock.patch.object(m, "has_mod", return_value=True), mock.patch.object(m, "server_pid", return_value=""):
            self.assertFalse(m.send("%9", "[m1] hi"))


class SecondWhileFirstWaits(unittest.TestCase):
    def test_an_earlier_one_still_waiting_is_a_wait_not_a_failure(self):
        # QA 12-21: the runner's retry found the first .do still there, send failed (exit 1) and type_in typed it into Claude Code's queue
        m = load()
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_DATA_HOME": d}):
            box = os.path.join(d, "hivemux", "mod")
            os.makedirs(box)
            with open(os.path.join(box, "77-9.do"), "w") as f:
                f.write("{}")
            with mock.patch.object(m, "has_mod", return_value=True), mock.patch.object(m, "server_pid", return_value="77"), mock.patch.object(m.time, "sleep"):
                self.assertIsNone(m.send("%9", "[m2] again"))

    def test_type_in_free_never_types_into_a_working_claude(self):
        import sys
        sys.path.insert(0, BIN)
        import hivemux_type as t
        for st in ("run", "test", "wait"):
            with mock.patch.object(t, "tmux", return_value=st), mock.patch.object(t, "mark_typed"), \
                    mock.patch.object(t, "prompt_free", return_value=True), mock.patch.object(t, "send") as typed, \
                    mock.patch.object(t.subprocess, "run", return_value=mock.Mock(returncode=1)):
                self.assertFalse(t.type_in("%9", "[m1] hi", free=True))
                typed.assert_not_called()


class CardBadge(unittest.TestCase):
    def test_hold_reason_read_from_why_file(self):
        import importlib.machinery, importlib.util
        loader = importlib.machinery.SourceFileLoader("hivemux_team_t", os.path.join(BIN, "hivemux-team"))
        spec = importlib.util.spec_from_loader("hivemux_team_t", loader)
        m = importlib.util.module_from_spec(spec)
        sys_path = BIN
        import sys
        sys.path.insert(0, sys_path)
        loader.exec_module(m)
        m.tmux = lambda *a: "77\n"
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_DATA_HOME": d}):
            box = os.path.join(d, "hivemux", "mod"); os.makedirs(box)
            self.assertEqual(m.mod_hold("%7"), "")
            open(os.path.join(box, "77-7.do"), "w").write("{}")
            open(os.path.join(box, "77-7.do.why"), "w").write("busy")
            self.assertEqual(m.mod_hold("%7"), "busy")
            os.unlink(os.path.join(box, "77-7.do"))              # taken: no longer waiting
            self.assertEqual(m.mod_hold("%7"), "")

    def test_dialog_is_a_wait_and_the_card_follows_the_server(self):
        # QA 12-21 (0b2335d): a permission dialog read as a draft; the POST reply's held was ignored; Send again double click undid itself
        root = os.path.dirname(HERE)
        py = open(os.path.join(root, "bin", "hivemux-team"), encoding="utf-8").read()
        body = py[py.index("def question_answer"):py.index("HOLD_KO = ")]
        self.assertIn('in ("wait", "run", "test")', body)
        html = open(os.path.join(root, "share", "office", "team.html"), encoding="utf-8").read()
        for n in ("(r.held || {})[rid]", "s.hold", "Date.now() - s.at < 800", "(qRole(team(), x.q) || {}).hold"):
            self.assertIn(n, html)

    def test_card_shows_waiting_and_unsent_reason(self):
        html = open(os.path.join(os.path.dirname(HERE), "share", "office", "team.html"), encoding="utf-8").read()
        for n in ("기다리는 중 · ", "(qRole(t, q) || {}).hold", "s.why = no ? (r.ok ? fail[rid]", "const held = s.q && ((qRole(t, s.q) || {}).hold)"):
            self.assertIn(n, html)


if __name__ == "__main__":
    unittest.main()
