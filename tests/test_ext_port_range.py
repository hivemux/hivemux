import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import hivemux_ext  # noqa: E402


class PortRangeTest(unittest.TestCase):
    def test_port_above_65535_is_not_a_page(self):
        self.assertEqual(hivemux_ext.parse("Big\thttp://127.0.0.1:99999/\nEdge\thttp://localhost:65536/\n"), [])

    def test_valid_ports_still_pass(self):
        self.assertEqual(hivemux_ext.parse("A\thttp://127.0.0.1:65535/\nB\thttp://localhost:1/x\n"),
                         [("A", "http://127.0.0.1:65535/"), ("B", "http://localhost:1/x")])


if __name__ == "__main__":
    unittest.main()
