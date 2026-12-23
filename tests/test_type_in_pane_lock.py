import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import sys
import threading
import time
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
import hivemux_type as T


class PaneLock(unittest.TestCase):
    def test_two_typers_into_one_pane_never_overlap(self):
        spans = []

        def fake(pane, text, attach, offscreen, free):
            t0 = time.time()
            time.sleep(0.3)
            spans.append((t0, time.time(), text))
            return True

        with mock.patch.object(T, "_type_in", fake):
            ts = [threading.Thread(target=T.type_in, args=("%77", t)) for t in ("/rename n1", "[m1] from lead")]
            [t.start() for t in ts]
            [t.join() for t in ts]
        a, b = sorted(spans)
        self.assertLessEqual(a[1], b[0] + 0.001, spans)

    def test_other_panes_do_not_wait_and_a_lost_wait_types_nothing(self):
        with T.pane_lock("%78") as got1:
            self.assertTrue(got1)
            with T.pane_lock("%79") as other:
                self.assertTrue(other)
            with mock.patch.object(T, "_type_in", side_effect=AssertionError("typed without the lock")), \
                 mock.patch.object(T, "TYPE_LOCK_WAIT", 0.3):
                self.assertFalse(T.type_in("%78", "x"))


if __name__ == "__main__":
    unittest.main()
