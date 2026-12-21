import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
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

    def test_screen_with_no_line_is_named_by_its_own_process(self):
        opts = {"@hivemux-remote-from": ""}
        sets = {}

        def fake(*a):
            if a[0] == "list-clients":
                return "/dev/ttys5 77\n"
            if a[0] == "show":
                return opts.get(a[-1], "")
            if a[0] == "set":
                sets[a[-2]] = a[-1]
            return ""
        with mock.patch.object(hivemux_clients, "remote_names", return_value={"/dev/ttys5"}), \
             mock.patch.object(hivemux_clients, "mac_of", return_value="Mac-B"), \
             mock.patch.object(hivemux_clients, "tmux", side_effect=fake):
            hivemux_clients.sync()
        self.assertEqual(sets["@hivemux-remote-from"], "/dev/ttys5 Mac-B")

    def test_a_line_noted_just_before_the_screen_attaches_stays(self):
        opts = {"@hivemux-remote-from": "/dev/ttys9 Mac-A"}
        sets = {}

        def fake(*a):
            if a[0] == "show":
                return opts.get(a[-1], "")
            if a[0] == "set":
                sets[a[-2]] = a[-1]
            return ""
        with mock.patch.object(hivemux_clients, "remote_names", return_value=set()), \
             mock.patch.object(hivemux_clients, "tmux", side_effect=fake):
            hivemux_clients.sync()
        self.assertNotIn("@hivemux-remote-from", sets)


if __name__ == "__main__":
    unittest.main()
