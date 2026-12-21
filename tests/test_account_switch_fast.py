import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import re
import subprocess
import sys
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)


class AccountSwitchFastTest(unittest.TestCase):
    def test_claude_pid_reads_a_given_process_table_without_ps(self):
        loader = importlib.machinery.SourceFileLoader("hm_account_fast", os.path.join(BIN, "hivemux-account"))
        acc = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(acc)
        kids = {"10": [("11", ["-zsh"])], "11": [("12", ["claude", "--resume"])]}
        saved = acc.subprocess.run
        acc.subprocess.run = lambda *a, **k: self.fail("ps was run")
        try:
            self.assertEqual(acc.claude_pid("10", kids), "12")
            self.assertIsNone(acc.claude_pid("99", kids))
        finally:
            acc.subprocess.run = saved

    def test_restarts_run_side_by_side_and_count_the_ones_left(self):
        src = open(os.path.join(BIN, "hivemux-claude-update")).read()
        fn = re.search(r"RESTART_AT_ONCE=\d+\npass\(\) \{.*?\n\}\n", src, re.S).group(0)
        script = fn + 'pending() { echo a b c d e f g h; }\nrestart() { sleep 0.5; [ "$1" != c ]; }\necho "left=$(pass)"\n'
        import time
        t = time.time()
        out = subprocess.run(["bash", "-c", script], capture_output=True, text=True).stdout
        self.assertEqual(out.strip(), "left=1")
        self.assertLess(time.time() - t, 3.0)     # eight one-second-ish waits in series would be 4 s

    def test_mark_stays_until_the_new_claude_is_up(self):
        src = open(os.path.join(BIN, "hivemux-claude-update")).read()
        body = src[src.index("resume() {"):src.index("pending() {")]
        self.assertLess(body.index('hivemux-resume"'), body.index("@claude_restart_pending"))


if __name__ == "__main__":
    unittest.main()
