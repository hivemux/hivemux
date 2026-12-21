import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")


def load_team():
    sys.path.insert(0, BIN)
    try:
        loader = importlib.machinery.SourceFileLoader("team_diet_under_test", os.path.join(BIN, "hivemux-team"))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(BIN)


class TeamDietCutOffTest(unittest.TestCase):
    def run_start(self, state, source):
        team = load_team()
        opts = {"@hivemux-diet": state, "@hivemux-diet-before": "123", "@hivemux-diet-trim": "1"}
        typed = []

        def fake_tmux(*a):
            if a[0] == "show":
                return opts.get(a[-1], "") + "\n"
            if a[0] == "set":
                if "-pu" in a or "-u" in a[1]:
                    opts.pop(a[-1], None)
                else:
                    opts[a[-2]] = a[-1]
            return ""

        team.tmux = fake_tmux
        team.record = lambda *a, **k: None
        team.role_of = lambda pane: ("s", "/nowhere", {}, {"id": "dev"})
        team.remember_pid = lambda *a, **k: None
        team.watch_runner = lambda *a, **k: None
        team.wait_free = lambda *a, **k: True
        team.start_note = lambda *a, **k: ("note", False)
        team.type_in = lambda pane, text, **k: typed.append(text)
        team.fresh_ask = lambda *a, **k: "read the notes"
        team.notes_path = lambda *a, **k: "/nowhere/notes.md"
        team.time.sleep = lambda *a: None
        team.on_start("%1", "sid", source)
        return opts, typed

    def test_resume_mid_diet_forgets_the_diet(self):
        for st in ("notes", "clear", "compacting"):
            opts, _ = self.run_start(st, "resume")
            self.assertEqual(opts.get("@hivemux-diet", ""), "", st)
            self.assertNotIn("@hivemux-diet-before", opts, st)
            self.assertNotIn("@hivemux-diet-trim", opts, st)

    def test_fresh_start_after_clear_carries_on(self):
        opts, typed = self.run_start("clear", "startup")
        self.assertEqual(opts.get("@hivemux-diet"), "after")
        self.assertEqual(typed, ["read the notes"])


if __name__ == "__main__":
    unittest.main()
