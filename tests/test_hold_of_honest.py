"""A waiting message's hold reason is what the pane shows: 'draft' only for text really seen in the prompt box; no prompt
line on screen is 'unseen'; a resting role with an empty box is 'free' (typed now), never 'draft'."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, shutil, sys, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_ho", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_team_ho", loader))
loader.exec_module(team)
import hivemux_inbox


class HoldOf(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.saved = {k: getattr(team, k) for k in ("mod_hold", "tmux", "prompt_text", "prompt_free")}
        self.addCleanup(lambda: [setattr(team, k, v) for k, v in self.saved.items()])
        team.mod_hold = lambda pane: ""
        hivemux_inbox.Inbox(self.d).send("planner", "user", "answer")      # one action waiting

    def hold(self, state, box):
        team.tmux = lambda *a, **k: state
        team.prompt_text = lambda pane: box
        team.prompt_free = lambda pane: box is not None and (not box or box.startswith('Try "'))
        return team.hold_of(self.d, "planner", "%1")

    def test_done_with_empty_box_is_not_a_draft(self):
        self.assertEqual(self.hold("done", ""), "free")
        self.assertEqual(self.hold("idle", ""), "free")
        self.assertEqual(self.hold("done", 'Try "fix it"'), "free")

    def test_no_prompt_line_is_its_own_reason(self):
        self.assertEqual(self.hold("done", None), "unseen")
        self.assertEqual(self.hold("", None), "unseen")

    def test_real_text_is_a_draft_and_states_still_count(self):
        self.assertEqual(self.hold("done", "half written"), "draft")
        self.assertEqual(self.hold("wait", ""), "dialog")
        self.assertEqual(self.hold("run", ""), "busy")


if __name__ == "__main__":
    unittest.main()
