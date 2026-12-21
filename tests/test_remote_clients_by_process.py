"""A screen is from another computer when its process runs under sshd: a stale name in a list must not make this Mac's own
terminal 'remote' (the bee office then opened on the other Mac)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin"))
import hivemux_clients as C  # noqa: E402

# pid -> (ppid, name): 10 tmux client under login under Ghostty (local); 20 tmux client under sshd-session (remote)
TABLE = {1: (0, "launchd"), 5: (1, "ghostty"), 6: (5, "login"), 10: (6, "tmux"), 15: (1, "sshd"), 16: (15, "sshd-session"), 17: (16, "zsh"), 20: (17, "tmux")}


class ByProcess(unittest.TestCase):
    def setUp(self):
        self.saved = (C.tmux, C.clients, C._procs)
        self.addCleanup(lambda: (setattr(C, "tmux", self.saved[0]), setattr(C, "clients", self.saved[1]), setattr(C, "_procs", self.saved[2])))
        self.opts = {"@hivemux-remote-clients": " /dev/ttys220 ", "@hivemux-remote-from": "/dev/ttys220 MacBook-Pro"}   # stale: ttys220 is now local
        self.set = []
        C.clients = lambda: [("/dev/ttys220", 10), ("/dev/ttys222", 20)]
        C._procs = lambda: TABLE

        def tmux(*a):
            if a[:2] == ("show", "-gqv"):
                return self.opts.get(a[2], "")
            if a[0] == "set":
                self.opts[a[2]] = a[3]; self.set.append(a[2])
            return ""
        C.tmux = tmux

    def test_ancestry(self):
        self.assertFalse(C.is_remote_pid(10, TABLE))
        self.assertTrue(C.is_remote_pid(20, TABLE))
        self.assertFalse(C.is_remote_pid(999, TABLE))

    def test_the_stale_name_does_not_make_the_local_terminal_remote(self):
        self.assertEqual(C.remote_names(), {"/dev/ttys222"})
        self.assertEqual(C.reconcile(["/dev/ttys220"]), {"/dev/ttys222"})              # listed, attached here, local: not remote
        self.assertEqual(C.reconcile(["/dev/ttys999"]), {"/dev/ttys999", "/dev/ttys222"})   # listed, attached nowhere: as listed

    def test_sync_rewrites_both_options_and_keeps_the_one_known_mac_name(self):
        C.sync()
        self.assertEqual(self.opts["@hivemux-remote-clients"].split(), ["/dev/ttys222"])
        self.assertEqual(self.opts["@hivemux-remote-from"], "/dev/ttys222 MacBook-Pro")

    def test_nothing_changes_when_it_already_matches(self):
        C.sync(); self.set.clear(); C.sync()
        self.assertEqual(self.set, [])


if __name__ == "__main__":
    unittest.main()
