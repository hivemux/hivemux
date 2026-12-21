import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import io
import os
import sys
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")


class FakeApp:
    def __init__(self):
        self.calls = []
        self._on_resize = lambda: self.calls.append("orig")
        self.renderer = mock.Mock()
        self.renderer.erase.side_effect = lambda **k: self.calls.append("erase")
        self.renderer.reset.side_effect = lambda *a, **k: self.calls.append("reset")

    def _request_absolute_cursor_position(self):
        self.calls.append("cursor")

    def _redraw(self):
        self.calls.append("redraw")


class ResizeTest(unittest.TestCase):
    def test_resize_asks_cursor_position_before_redraw(self):
        loader = importlib.machinery.SourceFileLoader("sdk_resize_under_test", os.path.join(BIN, "hivemux-sdk"))
        sdk = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(sdk)
        pin, app = sdk.Pinned(), FakeApp()
        pin.follow(app)
        pin.on = True
        with mock.patch.object(sys, "__stdout__", io.StringIO()):
            app._on_resize()
        self.assertIn("cursor", app.calls)
        self.assertIn("redraw", app.calls)
        self.assertLess(app.calls.index("cursor"), app.calls.index("redraw"))


if __name__ == "__main__":
    unittest.main()
