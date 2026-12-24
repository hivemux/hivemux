import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_runner", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(team)
import hivemux_inbox

TOML = 'id="p"\nname="p"\nversion=1\n[[role]]\nid="lead"\nname="lead"\nkind="lead"\nlead=true\n[[role]]\nid="r"\nname="r"\nkind="build"\n'


class RunnerForOpenWork(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)
        os.makedirs(self.folder + "/.hivemux")
        open(self.folder + "/.hivemux/team.toml", "w").write(TOML)
        self.ib = hivemux_inbox.Inbox(self.folder)
        self.kicks = []
        self.saved = {k: getattr(team, k) for k in ("inbox_of", "inbox_kick", "inbox_typer")}
        team.inbox_of = lambda s: (self.ib, s, self.folder)
        team.inbox_kick = lambda s: self.kicks.append(s)
        team.inbox_typer = lambda s: (lambda role, text: (self.ib.ack(role, text), True)[1])     # a quick Claude acks before send-keys returns
        self.addCleanup(lambda: [setattr(team, k, v) for k, v in self.saved.items()])

    def test_work_acked_before_the_waiting_check_still_gets_a_runner(self):
        mid, got = team.send_msg("qa", "r", "please fix", "lead")
        self.assertTrue(got)
        self.assertEqual([m["id"] for m in self.ib.open_items("r")], [mid])
        self.assertTrue(self.kicks, "open work without a runner")

    def test_a_turn_end_without_a_closing_line_arms_the_runner_and_a_closed_one_does_not(self):
        mid, _ = team.send_msg("qa", "r", "please fix", "lead")
        self.kicks.clear()
        tr = os.path.join(self.folder, "tr.jsonl")
        def reply(text):
            open(tr, "w").write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}) + "\n")
        reply("Looked into it.")
        team.inbox_turn_end("qa", self.folder, "r", tr)
        self.assertTrue(self.kicks)
        team.send_msg("qa", "lead", "fixed, see the patch", "r")      # the answer; a closing without one tells the sender
        self.kicks.clear()
        reply(f"Done: [m{mid}] fixed")
        team.inbox_turn_end("qa", self.folder, "r", tr)
        self.assertEqual((self.ib.open_items("r"), self.kicks), ([], []))

    def test_the_leads_own_open_work_never_starts_a_runner(self):
        team.send_msg("qa", "lead", "report", "r")       # taken and acked at once, never closed
        self.assertTrue(self.ib.open_items("lead"))
        self.assertFalse(self.ib.needs_runner("lead"))


if __name__ == "__main__":
    unittest.main()
