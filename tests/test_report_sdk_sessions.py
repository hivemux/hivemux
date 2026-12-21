"""A team role that runs through the Agent SDK works in SDK conversations, not in the Claude Code one sessions.tsv names:
the report counted 0 tokens for it (qa 12-19). Its SDK conversations go on sdk-sessions.tsv, and the report counts them
and the one going on now (handoff/<id>.sdk)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_sdk_sessions", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(team)


class SdkSessions(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.data = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.data, "handoff"))
        with open(os.path.join(self.d, "sessions.tsv"), "w") as f:
            f.write("core\tcc-1\nqa\tcc-2\n")
        self.p = [mock.patch.object(team, "team_dir", return_value=self.d),
                  mock.patch.object(team, "hm_data", side_effect=lambda *a: os.path.join(self.data, *a)),
                  mock.patch.object(team, "find_team", return_value="/proj"), mock.patch.object(team, "folder_of", return_value="/proj")]
        for x in self.p:
            x.start()
            self.addCleanup(x.stop)

    def tmux_for(self, role):
        return lambda *a: role if a[:2] == ("show", "-pqv") else "hivemux"

    def test_sdk_conversations_are_listed_once_and_counted(self):
        with mock.patch.object(team, "tmux", side_effect=self.tmux_for("core")):
            team.record_sdk("%1", "sdk-a")
            team.record_sdk("%1", "sdk-a")      # the same one again: once
            team.record_sdk("%1", "sdk-b")
        self.assertEqual(open(os.path.join(self.d, "sdk-sessions.tsv")).read(), "core\tsdk-a\ncore\tsdk-b\n")
        self.assertEqual(team.role_sessions("/proj"), {"core": ["cc-1", "sdk-a", "sdk-b"], "qa": ["cc-2"]})
        self.assertEqual(team.sessions("/proj"), {"core": "cc-1", "qa": "cc-2"})     # resume is unchanged

    def test_the_sdk_conversation_going_on_now_counts(self):
        with open(os.path.join(self.data, "handoff", "cc-2.sdk"), "w") as f:
            f.write("sdk-now\n")
        self.assertEqual(team.role_sessions("/proj")["qa"], ["cc-2", "sdk-now"])

    def test_a_pane_that_is_no_role_writes_nothing(self):
        with mock.patch.object(team, "tmux", side_effect=self.tmux_for("")):
            team.record_sdk("%1", "sdk-x")
        self.assertFalse(os.path.exists(os.path.join(self.d, "sdk-sessions.tsv")))


if __name__ == "__main__":
    unittest.main()
