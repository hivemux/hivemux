import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_s0", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(team)
import hivemux_records


def rows(d):
    c = sqlite3.connect(os.path.join(d, "notes", "records.sqlite"))
    try:
        return c.execute("SELECT role, via, body FROM prompts ORDER BY id").fetchall()
    finally:
        c.close()


class PromptRecordTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def on(self, text):
        found = ("s", self.d, {}, {"id": "dev"})
        with mock.patch.object(team, "role_of", return_value=found), mock.patch.object(team, "was_typed", return_value=False), \
             mock.patch.object(team, "team_dir", return_value=self.d), mock.patch.object(team, "tmux", return_value=""):
            team.on_prompt("%1", text)

    def test_long_korean_prompt_is_kept_whole(self):
        text = "한글 프롬프트 " * 300
        self.on(text)
        self.assertEqual(rows(self.d), [("dev", "prompt", text)])

    def test_teammate_and_slash_messages_are_not_the_users(self):
        self.on("[Cross-session] hello")
        self.on("/clear")
        self.assertFalse(os.path.exists(os.path.join(self.d, "notes", "records.sqlite")))

    def test_append_only_and_empty_is_skipped(self):
        self.assertEqual(hivemux_records.add_prompt(self.d, "dev", "page", "  "), 0)
        a = hivemux_records.add_prompt(self.d, "dev", "page", "one")
        b = hivemux_records.add_prompt(self.d, "dev", "ask", "two")
        self.assertLess(a, b)

    def test_failure_never_reaches_the_caller(self):
        with mock.patch.object(team, "team_dir", return_value="/nonexistent/x\0y"):
            team.log_prompt("f", "dev", "prompt", "x")

    def test_hook_passes_the_whole_prompt_on_stdin(self):
        src = open(os.path.join(BIN, "hivemux-hook"), encoding="utf-8").read()
        self.assertNotIn("head -c 400)\" >/dev/null", src)
        self.assertIn("prompted \"$TMUX_PANE\" -", src)


if __name__ == "__main__":
    unittest.main()
