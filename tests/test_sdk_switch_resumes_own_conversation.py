"""A code-update restart of a role started without --resume resumes its own conversation, not a new one."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)


class SwitchTest(unittest.TestCase):
    def run_switch(self, argv, conv, has_transcript=True):
        loader = importlib.machinery.SourceFileLoader("sdk_switch_under_test", os.path.join(BIN, "hivemux-sdk"))
        sdk = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(sdk)
        seen = []
        # patched on the real os module: undone after the call, and clean_env() pops only a copy of the environment
        with mock.patch.object(sdk.os, "execv", lambda path, args: seen.append(args)), \
                mock.patch.dict(os.environ, {}), mock.patch.object(sdk, "transcript_of", lambda sid: "/t/x.jsonl" if has_transcript else ""):
            sdk.switch(argv, None, conv)
        return seen[0]

    def test_role_without_resume_gets_its_conversation(self):
        args = self.run_switch(["--model", "opus", "--append-system-prompt-file", "/p.md"], "1830bed7")
        self.assertEqual(args[args.index("--resume") + 1], "1830bed7")

    def test_given_resume_is_kept(self):
        args = self.run_switch(["--resume", "aaa"], "bbb")
        self.assertEqual(args.count("--resume"), 1)
        self.assertEqual(args[args.index("--resume") + 1], "aaa")

    def test_nothing_said_yet_resumes_nothing(self):
        self.assertNotIn("--resume", self.run_switch(["--model", "opus"], "ccc", has_transcript=False))
        self.assertNotIn("--resume", self.run_switch(["--model", "opus"], ""))


class LeftConversationTest(unittest.TestCase):
    """An older image restarted without --resume (code from before switch() passed it): the new image resumes the pane's own"""

    def sdk(self):
        loader = importlib.machinery.SourceFileLoader("sdk_left_under_test", os.path.join(BIN, "hivemux-sdk"))
        m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(m)
        return m

    def left(self, vals=None, bools=(), age=600, prev="82b619c4", transcript=True, pane="%1"):
        m = self.sdk()
        with mock.patch.object(m, "exec_age", lambda: age), mock.patch.object(m, "tmux", lambda *a: prev + "\n"), \
                mock.patch.object(m, "transcript_of", lambda sid: "/t.jsonl" if transcript else ""):
            return m.left_conversation(pane, vals or {}, list(bools))

    def test_exec_into_a_running_pid_resumes_the_pane_conversation(self):
        self.assertEqual(self.left(), "82b619c4")

    def test_a_fresh_start_does_not(self):
        self.assertEqual(self.left(age=2), "")

    def test_given_resume_continue_no_pane_or_no_transcript_do_not(self):
        self.assertEqual(self.left({"--resume": "x"}), "")
        self.assertEqual(self.left(bools=["--continue"]), "")
        self.assertEqual(self.left(pane=""), "")
        self.assertEqual(self.left(transcript=False), "")
        self.assertEqual(self.left(prev=""), "")

    def test_exec_age_of_this_test_process_is_small(self):
        m = self.sdk()
        self.assertLess(m.exec_age(), 30 + 3600)     # parses ps etime without failing


if __name__ == "__main__":
    unittest.main()
