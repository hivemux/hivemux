import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import hivemux_ext  # noqa: E402


class ExtPortBoundsTest(unittest.TestCase):
    def test_out_of_range_ports_dropped(self):
        out = "Big\thttp://127.0.0.1:70000/\nZero\thttp://localhost:0/\nOk\thttp://localhost:8080/p\n"
        self.assertEqual(hivemux_ext.parse(out), [("Ok", "http://localhost:8080/p")])


if __name__ == "__main__":
    unittest.main()
