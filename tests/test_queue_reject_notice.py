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

    def reject_named(self, task):
        for e in (".patch", ".msg"):
            open(f"{self.f}/.hivemux/queue/rejected/r__{task}{e}", "w").write("x\n")
        mid = self.ib.send("r", "queue", BODY.replace("fix2", task))
        time.sleep(0.003)
        self.ib.ack("r", f"[m{mid}] from queue: " + BODY.replace("fix2", task))
        return mid

    def test_closing_one_piece_never_closes_the_notice_of_a_similarly_named_one(self):
        # t2157d and t2157e share a stem; no --resends links them: closing e leaves d's notice open
        d, e = self.reject_named("t2157d"), self.reject_named("t2157e")
        self.assertTrue(self.q.close_reject("r", "t2157e", "resent", "t2157f"))
        self.assertEqual(self.followable(), [d])
        self.assertEqual(self.q.open_rejects(), [("r", "t2157d")])

    def test_a_line_names_a_piece_by_its_exact_name_or_by_its_resends_chain(self):
        self.reject_named("c3")
        said = lambda text: team.said_names_task(self.f, "r", "c3", text)
        self.assertTrue(said("Done: re-sent c3."))
        self.assertFalse(said("Done: re-sent c3b."))        # no suffix guess
        self.assertFalse(said("Done: re-sent c"))
        self.assertFalse(said("Done: re-sent c1."))          # c1 is no link of c3 yet
        os.makedirs(self.f + "/.hivemux/queue/rejected/closed", exist_ok=True)
        with open(self.f + "/.hivemux/queue/rejected/closed/closed.log", "a") as f:
            f.write("1\tr\tc1\tresent\tc3\n")             # c3 re-sent c1 (--resends c1)
        self.assertTrue(said("Done: re-sent c1."))           # the explicit link leads to the open c3

    def test_queued_with_nothing_re_sent_does_not_close_it_even_when_the_reject_came_within_5s_of_the_submit(self):
        self.reject(age=3)             # submitted 3 s before the reject
        self.turn_end("Queued: fix2 waits in the queue.")
        self.assertEqual(self.followable(), [self.mid])


if __name__ == "__main__":
    unittest.main()
