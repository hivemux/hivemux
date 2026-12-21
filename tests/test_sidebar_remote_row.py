import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util
import os
import re
import sys
import unittest

_BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
os.environ["HIVEMUX_LANG"] = "en"
sys.path.insert(0, _BIN)
_spec = importlib.util.spec_from_file_location("hivemux_sidebar_view_t", os.path.join(_BIN, "hivemux_sidebar_view.py"))
view = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(view)


def frame_text():
    out = view.render([], "", 60, 20)[0]
    return "\n".join(re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", l) for l in out)


class RemoteRowTest(unittest.TestCase):
    def tearDown(self):
        view.REMOTE_HERE = None
        if hasattr(view, "REMOTE_MAC"):
            view.REMOTE_MAC = None

    def test_row_shown_when_remote_attached_but_not_looking_here(self):
        # another Mac is attached to some other window: this window shows the row too
        view.REMOTE_HERE = None
        view.REMOTE_MAC = "Studio"
        self.assertIn("⇄", frame_text())

    def test_no_row_without_remote(self):
        view.REMOTE_HERE = None
        view.REMOTE_MAC = None
        self.assertNotIn("⇄", frame_text())


if __name__ == "__main__":
    unittest.main()
