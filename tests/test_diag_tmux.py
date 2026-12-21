import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
loader = importlib.machinery.SourceFileLoader("hivemux_diag", os.path.join(BIN, "hivemux-diag"))
spec = importlib.util.spec_from_loader("hivemux_diag", loader)
diag = importlib.util.module_from_spec(spec)
loader.exec_module(diag)

LOG = """\
100.000000 log opened
100.100000 client 0xaa IDENTIFY_CLIENTPID 11
100.100100 client 0xaa IDENTIFY_ENVIRON CLAUDE_CODE_MESSAGING_TOKEN=secret
100.100200 client 0xaa IDENTIFY_ENVIRON TMUX_PANE=%5
100.100300 client 0xaa name is client-11
100.200000 message: client-11 command: show-options -gqv @hivemux-scanner
100.250000 lost client 0xaa
100.300000 client 0xbb IDENTIFY_CLIENTPID 12
100.300100 client 0xbb IDENTIFY_ENVIRON TMUX_PANE=%9
100.300200 client 0xbb name is client-12
100.400000 message: client-12 command: show-options -pqv -t "%9" @claude_state
100.500000 client 0xcc IDENTIFY_CLIENTPID 13
100.500100 client 0xcc name is client-13
100.600000 message: client-13 command: set-option -g @hivemux-seen-MacBook-Pro 1796741047
100.650000 client 0xaa IDENTIFY_CLIENTPID 14
100.650100 client 0xaa name is client-14
100.660000 message: client-14 command: show-options -gqv @continuum-save-interval
100.700000 message: /dev/ttys171 command: select-window -t %3
100.800000 lost client 0xaa
102.000000 log closed
"""


class DiagTest(unittest.TestCase):
    def test_counts_by_kind_and_command(self):
        count, lost, secs = diag.summarize(LOG.splitlines(), {"%5": "hivemux-sidebar", "%9": "claude"})
        self.assertEqual(count[("sidebar", "show-options -gqv @hivemux-scanner")], 1)
        self.assertEqual(count[("a pane (a Claude's hook, a shell)", 'show-options -pqv -t "%N" @claude_state')], 1)
        self.assertEqual(count[("no pane (a job or ssh)", "set-option -g @hivemux-seen-<mac> T")], 1)
        self.assertEqual(count[("a screen (keys, mouse, hooks)", "select-window -t %N")], 1)
        # client-14 reuses address 0xaa and has no pane: it is not the sidebar that held it before
        self.assertEqual(count[("no pane (a job or ssh)", "show-options -gqv @continuum-save-interval")], 1)
        self.assertEqual(lost, 2)
        self.assertAlmostEqual(secs, 2.0)

    def test_nothing_of_the_environment_is_kept(self):
        count, _, _ = diag.summarize(LOG.splitlines(), {})
        self.assertNotIn("secret", repr(count))


if __name__ == "__main__":
    unittest.main()
