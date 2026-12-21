import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_show_url", os.path.join(BIN, "hivemux-show"))
show = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(show)

TABLE = "3002 3000 node\n47820 47820 hivemux-autopilot\n50001 47999 Python\n"


class UrlMenuItem(unittest.TestCase):
    def mapped(self, url, table=TABLE, wait=0.0):
        with mock.patch.object(show, "tmux", return_value=table):
            return show.mapped(url, "Mac", wait)

    def test_the_port_becomes_the_one_the_other_mac_reaches_it_by(self):
        self.assertEqual(self.mapped("http://127.0.0.1:3000/a?b=1"), "http://127.0.0.1:3002/a?b=1")
        self.assertEqual(self.mapped("http://localhost:47999"), "http://127.0.0.1:50001")

    def test_a_port_not_forwarded_is_none_after_the_wait(self):
        self.assertIsNone(self.mapped("http://127.0.0.1:9/"))

    def test_an_address_that_is_not_this_mac_is_left_alone(self):
        self.assertEqual(self.mapped("https://example.com/x"), "https://example.com/x")

    def test_this_macs_own_screen_is_not_mapped(self):
        self.assertEqual(show.mapped("http://127.0.0.1:3000/", None), "http://127.0.0.1:3000/")

    def test_run_takes_the_first_address_and_opens_it_where_the_screen_is(self):
        opened = []
        with mock.patch.object(show, "tmux", return_value=""), \
             mock.patch.object(show, "mac_of", return_value=(None, None)), \
             mock.patch.object(show, "main", side_effect=lambda a: opened.append(a) or 0):
            rc = show.run_url("/dev/ttys9", "printf 'warming up\\nhttp://127.0.0.1:47820/inbox\\nmore\\n'")
        self.assertEqual(rc, 0)
        self.assertEqual(opened, [["--client", "/dev/ttys9", "http://127.0.0.1:47820/inbox"]])

    def test_no_address_is_said_not_silent(self):
        said = []
        with mock.patch.object(show, "tmux", side_effect=lambda *a: said.append(a) or ""), \
             mock.patch.object(show, "mac_of", return_value=(None, None)):
            rc = show.run_url("/dev/ttys9", "echo nothing here")
        self.assertEqual(rc, 1)
        self.assertTrue(any("display-message" in a for a in said))


if __name__ == "__main__":
    unittest.main()
