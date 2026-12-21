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


if __name__ == "__main__":
    unittest.main()
