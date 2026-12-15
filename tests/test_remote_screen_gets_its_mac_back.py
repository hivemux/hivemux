import os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bin"))
import hivemux_clients


class ScreenLostItsMac(unittest.TestCase):
    def test_second_screen_takes_the_only_known_mac(self):
        opts = {"@hivemux-remote-from": "/dev/ttys1 Mac-A", "@hivemux-remote-clients": " /dev/ttys1 "}
        sets = {}

        def fake(*a):
            if a[0] == "show":
                return opts.get(a[-1], "")
            if a[0] == "set":
                sets[a[-2]] = a[-1]
            return ""
        with mock.patch.object(hivemux_clients, "remote_names", return_value={"/dev/ttys1", "/dev/ttys2"}), \
             mock.patch.object(hivemux_clients, "tmux", side_effect=fake):
            hivemux_clients.sync()
        self.assertEqual(sets["@hivemux-remote-from"].splitlines(), ["/dev/ttys1 Mac-A", "/dev/ttys2 Mac-A"])


if __name__ == "__main__":
    unittest.main()
