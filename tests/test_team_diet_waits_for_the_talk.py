"""A diet whose notes are written does not /clear while the user is talking with the role: it waits as any held diet."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")


def load_team():
    sys.path.insert(0, BIN)
    try:
        loader = importlib.machinery.SourceFileLoader("team_diet_talk", os.path.join(BIN, "hivemux-team"))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(BIN)


class DietWaitsForTheTalkTest(unittest.TestCase):
    def stop(self, opts, typing, n=100000):
        team = load_team()
        typed = []

        def fake_tmux(*a):
            if a[0] == "show":
                return opts.get(a[-1], "") + "\n"
            if a[0] == "set":
                if "-pu" in a:
                    opts.pop(a[-1], None)
                else:
                    opts[a[-2]] = a[-1]
            return ""

        role = {"id": "lead", "diet": {"how": "renew", "notes": 4000, "at": 120}}
        team.tmux = fake_tmux
        team.ctx_tokens = lambda *a, **k: n
        team.role_of = lambda pane: ("s", "/nowhere", {}, role)
        team.waits_start = lambda *a: None
        team.new_questions = lambda *a: False
        team.wait_free = lambda *a, **k: True
        team.prompt_free = lambda p: True
        team.diet_line = lambda *a: 120000
        team.notes_path = lambda *a: "/nonexistent/notes.md"
        team.typing = lambda p: typing
        team.type_in = lambda pane, text, **k: typed.append(text)
        with mock.patch.object(subprocess, "Popen"):
            team.on_stop("%1", "/nowhere/t.jsonl")
        return opts, typed

    def test_clears_when_nobody_is_talking(self):
        opts, typed = self.stop({"@hivemux-diet": "notes", "@claude_state": "done"}, typing=False)
        self.assertEqual(typed, ["/clear"])
        self.assertEqual(opts["@hivemux-diet"], "clear")

    def test_waits_when_the_user_spoke_after_the_notes_were_asked(self):
        opts, typed = self.stop({"@hivemux-diet": "notes", "@hivemux-diet-user": "1", "@claude_state": "done"}, typing=False)
        self.assertEqual(typed, [])
        self.assertEqual(opts["@hivemux-diet"], "pending")
        self.assertEqual(opts["@hivemux-asked"], "1")

    def test_waits_when_the_user_is_typing_in_the_window(self):
        opts, typed = self.stop({"@hivemux-diet": "notes", "@claude_state": "done"}, typing=True)
        self.assertEqual(typed, [])
        self.assertEqual(opts["@hivemux-diet"], "pending")

    def test_far_past_the_line_it_goes_ahead(self):
        opts, typed = self.stop({"@hivemux-diet": "notes", "@hivemux-diet-user": "1", "@claude_state": "done"}, typing=True, n=200000)
        self.assertEqual(typed, ["/clear"])


if __name__ == "__main__":
    unittest.main()
