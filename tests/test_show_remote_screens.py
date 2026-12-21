import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, sys, time, unittest
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmshow_t", os.path.join(BIN, "hivemux-show"))
S = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmshow_t", l)); l.exec_module(S)


class RemoteScreens(unittest.TestCase):
    def setUp(self):
        self.opts = {}
        self.saved = S.tmux
        S.tmux = lambda *a: self.opts.get(a[-1] if a[0] == "show" else "", "")

    def tearDown(self):
        S.tmux = self.saved

    def test_a_screen_the_list_lost_is_still_remote_through_remote_from(self):
        # the detach hook of an older screen wrote the list over the one that just attached
        self.opts = {"@hivemux-remote-clients": "  /dev/ttys197 ", "@hivemux-remote-from": "/dev/ttys270 MacBook-Pro",
                     "@hivemux-seen-MacBook-Pro": str(int(time.time())), "@hivemux-name-MacBook-Pro": "MacBook"}
        self.assertEqual(S.mac_of("/dev/ttys270"), ("MacBook-Pro", "MacBook"))

    def test_a_screen_on_this_mac_is_not_remote(self):
        self.opts = {"@hivemux-remote-clients": " /dev/ttys270 ", "@hivemux-remote-from": "/dev/ttys270 MacBook-Pro"}
        self.assertEqual(S.mac_of("/dev/ttys171"), (None, None))


if __name__ == "__main__":
    unittest.main()
