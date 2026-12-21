import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util
import os
import time
import unittest

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "hivemux_waits.py")
_spec = importlib.util.spec_from_file_location("hivemux_waits", _PATH)
waits = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(waits)


def local(y, mo, d, h, mi):
    return time.mktime((y, mo, d, h, mi, 0, 0, 0, -1))


class SinceEpochTest(unittest.TestCase):
    NOW = local(2026, 6, 15, 12, 0)

    def test_past_time_is_today(self):
        self.assertEqual(waits.since_epoch("10", "30", self.NOW), local(2026, 6, 15, 10, 30))

    def test_future_time_is_yesterday(self):
        self.assertEqual(waits.since_epoch("23", "45", self.NOW), local(2026, 6, 15, 23, 45) - 86400)


if __name__ == "__main__":
    unittest.main()
