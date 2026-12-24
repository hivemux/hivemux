import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_reject", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(team)
import hivemux_inbox
import hivemux_queue

TOML = ('id="p"\nname="p"\nversion=1\n[[role]]\nid="lead"\nname="lead"\nkind="lead"\nlead=true\n[[role]]\nid="r"\nname="r"\nkind="build"\n'
        '[queue]\nbase="main"\ntest="true"\nship="true"\n')
BODY = "queue: fix2 was rejected, it does not apply on top of what is already queued (conflict). Rebase on the latest, then submit again."


class RejectNotice(unittest.TestCase):
    def setUp(self):
        self.f = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.f, True)
        os.makedirs(self.f + "/.hivemux/queue/rejected")
        open(self.f + "/.hivemux/team.toml", "w").write(TOML)
        self.age = 0
        self.q = hivemux_queue.Queue(self.f, {"base": "main"}, None)
        self.ib = hivemux_inbox.Inbox(self.f)

    def reject(self, age=0):
        for e in (".patch", ".msg"):
            p = self.f + "/.hivemux/queue/rejected/r__fix2" + e
            open(p, "w").write("x\n")
            os.utime(p, (time.time() - age,) * 2)
        self.mid = self.ib.send("r", "queue", BODY)
        time.sleep(0.003)
        self.ib.ack("r", f"[m{self.mid}] from queue: {BODY}")

    def turn_end(self, text):
        tr = self.f + "/tr.jsonl"
        open(tr, "a").write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}) + "\n")
        saved = team.inbox_kick
        team.inbox_kick = lambda s: None
        try:
            team.inbox_turn_end("qa", self.f, "r", tr)
        finally:
            team.inbox_kick = saved

    def followable(self):
        return [m["id"] for m in self.ib.open_items("r") if hivemux_inbox.followable(m)]

    def test_done_does_not_close_the_notice_while_the_piece_is_still_rejected(self):
        self.reject()
        self.turn_end("Done: moved on, not re-sending.")
        self.assertEqual((self.q.open_rejects(), self.followable()), ([("r", "fix2")], [self.mid]))

    def test_a_drop_closes_the_notice(self):
        self.reject()
        self.q.drop("r", "fix2", "superseded:fix3")
        self.assertEqual((self.q.open_rejects(), self.followable()), ([], []))

    def test_a_drop_before_the_ack_is_written_leaves_the_notice_closed(self):
        # the role acts on the notice at once: the drop runs before its ack lands (qa step3d S1: woken twice after the drop)
        for e in (".patch", ".msg"):
            open(self.f + "/.hivemux/queue/rejected/r__fix2" + e, "w").write("x\n")
        self.mid = self.ib.send("r", "queue", BODY)
        self.ib.mark_sent("r", [self.mid]) if hasattr(self.ib, "mark_sent") else open(self.ib.path("r", self.mid, "sent"), "w").write("{}")
        self.q.drop("r", "fix2", "superseded:fix3")
        self.ib.ack("r", f"[m{self.mid}] from queue: {BODY}")
        self.assertEqual(self.followable(), [])
        self.assertEqual([m["id"] for m in self.ib.open_items("r", with_spent=True)], [])

    def test_a_drop_before_the_notice_is_typed_withdraws_it(self):
        for e in (".patch", ".msg"):
            open(self.f + "/.hivemux/queue/rejected/r__fix2" + e, "w").write("x\n")
        self.mid = self.ib.send("r", "queue", BODY)
        self.q.drop("r", "fix2", "superseded:fix3")
        self.assertEqual(self.ib.waiting("r"), [])

    def test_a_resend_under_the_same_name_or_resends_closes_the_notice(self):
        self.reject()
        self.assertTrue(self.q.close_reject("r", "fix2", "resent", "fix2b"))
        self.assertEqual(self.followable(), [])

    def test_queued_with_nothing_re_sent_does_not_close_it_even_when_the_reject_came_within_5s_of_the_submit(self):
        self.reject(age=3)             # submitted 3 s before the reject
        self.turn_end("Queued: fix2 waits in the queue.")
        self.assertEqual(self.followable(), [self.mid])


if __name__ == "__main__":
    unittest.main()
