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

    def test_typed_but_not_acked_is_not_free(self):
        ib = hivemux_inbox.Inbox(self.d)
        self.assertEqual(self.hold("done", ""), "free")
        mid = ib.waiting("planner")[0]["id"]
        with open(ib.path("planner", mid, "sent"), "w") as f:
            f.write('{"at": 1, "tries": 1, "with": []}')
        self.assertEqual(self.hold("done", ""), "busy")          # typed, the pane shows nothing yet

    def test_delivery_running_is_not_free(self):
        ib = hivemux_inbox.Inbox(self.d)
        seen = []

        def typer(role, text):
            seen.append((ib.in_flight(role), self.hold("done", "")))
            return True
        self.assertEqual(ib.deliver("planner", typer), "typed")
        self.assertEqual(seen, [(True, "busy")])                  # while the typer runs, the marker says so
        self.assertFalse(os.path.exists(os.path.join(ib.dir("planner"), ".delivering")))

    def test_reader_never_blocks_a_delivery(self):
        ib = hivemux_inbox.Inbox(self.d)
        with open(os.path.join(ib.dir("planner"), ".delivering"), "w") as f:
            f.write(str(os.getpid()))                             # a reader sees a delivery; the lock itself stays free
        self.assertTrue(ib.in_flight("planner"))
        self.assertEqual(ib.deliver("planner", lambda r, t: True), "typed")

    def test_dead_marker_is_no_delivery(self):
        ib = hivemux_inbox.Inbox(self.d)
        with open(os.path.join(ib.dir("planner"), ".delivering"), "w") as f:
            f.write("2999999")
        self.assertFalse(ib.in_flight("planner"))


if __name__ == "__main__":
    unittest.main()


class SendReturnsCodes(unittest.TestCase):
    """question_answer's "held" is the code the page maps to words (busy, dialog, draft, unseen), not a translated phrase"""
    def test_held_is_a_code(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(d, ".hivemux"))
        qpath = os.path.join(d, "q.md")
        open(qpath, "w", encoding="utf-8").write("## planner · 10:55 (waiting for an answer)\nWhich?\n")
        keys = ("project", "load", "team_dir", "panes", "deliver_msg", "_put", "hold_of", "prompt_free", "tmux", "label", "log_prompt", "locked")
        saved = {k: getattr(team, k) for k in keys}
        self.addCleanup(lambda: [setattr(team, k, v) for k, v in saved.items()])
        role = {"id": "planner", "name": "planner", "name_en": "planner", "lead": False}
        team.project = lambda s: ("s", d)
        team.load = lambda t: {"role": [role]}
        team.team_dir = lambda f: d
        team.panes = lambda s: [{"role": "planner", "pane": "%1", "cmd": "claude"}]
        team.tmux = lambda *a, **k: "done"
        team.prompt_free = lambda p: True
        team.label = lambda r: r["id"]
        team.log_prompt = lambda *a, **k: None
        team.deliver_msg = lambda *a, **k: False
        seen = []
        real_put = team._put
        team._put = lambda path, text: (seen.append(len(hivemux_inbox.Inbox(d).waiting("planner"))), real_put(path, text))[1]
        team.hold_of = lambda folder, rid, pane: "busy"
        os.replace(qpath, os.path.join(d, "questions.md"))
        r = team.question_answer("s", [{"index": 0, "head": "planner · 10:55 (waiting for an answer)", "text": "A"}])
        self.assertEqual(r["held"], {"planner": "busy"})
        self.assertEqual(seen, [1])      # the answer waits in the inbox before the file marks it answered: a poll in between sees the hold


class SameWords(unittest.TestCase):
    """the page's holdWhy and the server's HOLD_KO / HOLD_EN say the same words for each code"""
    def test_page_and_server_words_match(self):
        import re
        html = open(os.path.join(BIN, "..", "share", "office", "team.html"), encoding="utf-8").read()
        fn = html[html.index("const holdWhy"):].split("\n")[0]
        for code in ("dialog", "draft", "unseen"):
            m = re.search(r"h === '%s' \? \(ko \? '([^']+)' : '([^']+)'\)" % code, fn)
            self.assertTrue(m, code)
            self.assertEqual((m.group(1), m.group(2)), (team.HOLD_KO[code], team.HOLD_EN[code]), code)
