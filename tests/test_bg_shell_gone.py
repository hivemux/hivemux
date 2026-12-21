import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
spec = importlib.util.spec_from_file_location("hivemux_sidebar_view", os.path.join(HERE, "..", "bin", "hivemux_sidebar_view.py"))
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)


class BgShellGoneTest(unittest.TestCase):
    def run_polls(self, screen, n):
        calls = []

        def fake_tmux(*a):
            calls.append(a)
            if a[0] == "display":
                return "0\n"
            if a[0] == "capture-pane":
                return screen
            return ""

        old_tmux, old_wake = sv.tmux, sv.wake_others
        sv.tmux, sv.wake_others = fake_tmux, lambda *a, **k: None
        # today's code counts the shells with ps (bg_shells); the fix's own version read Claude's footer
        has_ps = hasattr(sv, "bg_shells")
        old_bg = getattr(sv, "bg_shells", None)
        if has_ps:
            sv.bg_shells = lambda items: {p["pane_id"]: ([("sleep 1", 0.0)] if "1 shell" in screen else []) for p in items}
        try:
            p = {"pane_id": "%1", "@claude_state": "run", "@claude_state_at": "100", "@claude_bg": "0 1"}
            runs = {}
            for i in range(n):
                if hasattr(sv, "clear_bg_shells"):
                    sv.clear_bg_shells(p, runs, 200 + i)
                else:
                    sv.clear_interrupted([p], runs, 200 + 3 * i)
            return p
        finally:
            if has_ps:
                sv.bg_shells = old_bg
            sv.tmux, sv.wake_others = old_tmux, old_wake

    def test_shell_gone_from_footer_ends_wait(self):
        p = self.run_polls("some output\n❯ \n  ? for shortcuts\n", 3)
        self.assertEqual(p["@claude_state"], "done")

    def test_shell_still_in_footer_keeps_wait(self):
        p = self.run_polls("some output\n❯ \n  · 1 shell · ↓ to manage\n", 5)
        self.assertEqual(p["@claude_state"], "run")


if __name__ == "__main__":
    unittest.main()
