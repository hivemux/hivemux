import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import io
import os
import sys
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)


class RewrapTest(unittest.TestCase):
    def test_answer_printed_narrow_is_drawn_wide_after_resize(self):
        loader = importlib.machinery.SourceFileLoader("sdk_rewrap_under_test", os.path.join(BIN, "hivemux-sdk"))
        sdk = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(sdk)
        width = [40]
        pin = sdk.Pinned()
        pin.on = True
        pin.rows = 30
        tx = sdk.Transcript(pin.out, "/tmp")
        text = " ".join(["word"] * 30)      # 149 characters, one paragraph
        with mock.patch.object(sdk, "cols", lambda: width[0]), \
                mock.patch.object(sys, "__stdout__", io.StringIO()):
            tx.text(text)
            narrow = [sdk.plain(l) for l in pin.past if "word" in sdk.plain(l)]
            width[0] = 200
            try:
                pin.again()
            except Exception:
                pass            # drawing the screen is not under test; what past holds is
            wide = [sdk.plain(l) for l in pin.past if "word" in sdk.plain(l)]
        self.assertGreater(len(narrow), 1)
        self.assertEqual(len(wide), 1, wide)


if __name__ == "__main__":
    unittest.main()
