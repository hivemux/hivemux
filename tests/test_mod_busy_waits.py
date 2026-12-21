"""A mod pane that is busy keeps the message in its file (exit 2); type_in then does not type it."""
import importlib.machinery, importlib.util, os, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(os.path.dirname(HERE), "bin")


def load():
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
            open(os.path.join(box, "9.do.why"), "w").write("busy")
            with mock.patch.object(m, "has_mod", return_value=True):
                self.assertIsNone(m.send("%9", "[m1] hi"))
            self.assertTrue(os.path.exists(os.path.join(box, "9.do")))

    def test_type_in_does_not_type_when_waiting(self):
        import sys
        sys.path.insert(0, BIN)
        import hivemux_type as t
        run = mock.Mock(return_value=mock.Mock(returncode=2))
        with mock.patch.object(t.subprocess, "run", run), mock.patch.object(t, "mark_typed"), \
                mock.patch.object(t, "send") as typed:
            self.assertFalse(t.type_in("%9", "[m1] hi"))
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
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_DATA_HOME": d}):
            box = os.path.join(d, "hivemux", "mod"); os.makedirs(box)
            self.assertEqual(m.mod_hold("%7"), "")
            open(os.path.join(box, "7.do"), "w").write("{}")
            open(os.path.join(box, "7.do.why"), "w").write("busy")
            self.assertEqual(m.mod_hold("%7"), "busy")
            os.unlink(os.path.join(box, "7.do"))              # taken: no longer waiting
            self.assertEqual(m.mod_hold("%7"), "")

    def test_card_shows_waiting_and_unsent_reason(self):
        html = open(os.path.join(os.path.dirname(HERE), "share", "office", "team.html"), encoding="utf-8").read()
        for n in ("기다리는 중 · ", "(qRole(t, q) || {}).hold", "s.why = r.ok ? ''"):
            self.assertIn(n, html)


if __name__ == "__main__":
    unittest.main()
