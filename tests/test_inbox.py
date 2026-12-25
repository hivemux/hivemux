"""The inbox: a message is a file first; typed when the role rests; acked when its [m<id>] comes back as a turn."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bin"))
import hivemux_inbox as hi


class InboxTest(unittest.TestCase):
    def setUp(self):
        self.ib = hi.Inbox(tempfile.mkdtemp(), ack_after=100, max_tries=2)
        self.typed, self.ready = [], True

    def typer(self, role, text):
        if not self.ready:
            return False
        self.typed.append((role, text))
        return True

    def test_held_message_waits_for_its_time_and_withdraw_means_never(self):
        import time
        later = self.ib.send("dev", "lead", "at nine", at=time.time() + 3600)
        self.assertEqual(self.ib.deliver("dev", self.typer), "idle")
        self.assertEqual([m["id"] for m in self.ib.held("dev")], [later])
        self.assertEqual(self.ib.deliver("dev", self.typer, now=time.time() + 7200), "typed")
        gone = self.ib.send("dev", "lead", "never")
        self.assertEqual(self.ib.withdraw("dev", gone), "withdrawn")
        self.assertEqual(self.ib.find("m" + gone), ("dev", gone))
        self.ib.ack("dev", self.typed[0][1])
        self.assertEqual(self.ib.deliver("dev", self.typer), "idle")
        self.assertEqual(len(self.typed), 1)
        taken = self.ib.send("dev", "lead", "taken")
        self.ib.deliver("dev", self.typer)
        self.ib.ack("dev", self.typed[1][1])
        self.assertEqual(self.ib.withdraw("dev", taken), "delivered")
        self.assertEqual(self.ib.withdraw("dev", "nope12345"), "none")

    def test_withdraw_waits_for_the_delivery_lock_and_a_typed_one_is_too_late(self):
        # QA 12-22: withdraw wrote without the role lock, so deliver() typed a message that was withdrawn at the same moment
        import fcntl, threading, time
        mid = self.ib.send("dev", "lead", "race")
        with open(os.path.join(self.ib.dir("dev"), ".lock"), "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            out = []
            t = threading.Thread(target=lambda: out.append(self.ib.withdraw("dev", mid)))
            t.start(); time.sleep(0.3)
            self.assertEqual(out, [])
            self.assertEqual(self.ib.deliver("dev", self.typer), "busy")
            fcntl.flock(lk, fcntl.LOCK_UN)
        t.join()
        self.assertEqual(out, ["withdrawn"])
        mid2 = self.ib.send("dev", "lead", "typed first")
        self.assertEqual(self.ib.deliver("dev", self.typer), "typed")
        self.assertEqual(self.ib.withdraw("dev", mid2), "delivered")

    def test_withdrawn_copy_in_the_prompt_box_is_cleared(self):
        mid = self.ib.send("dev", "lead", "x")
        self.ib.withdraw("dev", mid)
        self.assertEqual(self.ib.sweep("dev", f"[m{mid}] from lead: x", 120), "clear")

    def test_open_work_closes_only_with_a_closing_line(self):
        mid = self.ib.send("dev", "lead", "do x")
        self.ib.deliver("dev", self.typer)
        self.assertEqual(self.ib.open_items("dev"), [])                    # not taken yet
        self.ib.ack("dev", self.typed[0][1])
        self.assertEqual([m["id"] for m in self.ib.open_items("dev")], [mid])
        self.assertEqual(self.ib.open_items("dev", skip_from=("lead",)), [])
        self.assertEqual(self.ib.close_open("dev"), 1)
        self.assertEqual(self.ib.open_items("dev"), [])

    def test_busy_keeps_the_message_and_nothing_is_lost(self):
        mid = self.ib.send("dev", "lead", "do x")
        self.ready = False
        self.assertEqual(self.ib.deliver("dev", self.typer), "busy")
        self.assertEqual(self.ib.state("dev", mid), "new")
        self.ready = True
        self.assertEqual(self.ib.deliver("dev", self.typer), "typed")
        self.assertEqual(self.typed[0][1], f"[m{mid}] from lead: do x")

    def test_ack_by_id_in_the_prompt(self):
        mid = self.ib.send("dev", "lead", "do x")
        self.ib.deliver("dev", self.typer)
        self.assertEqual(self.ib.deliver("dev", self.typer, now=__import__("time").time() + 1), "waiting")
        self.assertEqual(self.ib.ack("dev", self.typed[0][1]), mid)
        self.assertEqual(self.ib.state("dev", mid), "acked")
        self.assertEqual(self.ib.deliver("dev", self.typer), "idle")
        self.assertEqual(self.ib.ack("dev", "hello"), "")
        self.assertEqual(self.ib.ack("dev", "[m123456789] forged"), "")     # unknown id

    def test_not_acked_is_typed_again_then_stuck_not_looped(self):
        import time
        mid = self.ib.send("dev", "lead", "do x")
        t = time.time()
        self.assertEqual(self.ib.deliver("dev", self.typer, now=t), "typed")
        self.assertEqual(self.ib.deliver("dev", self.typer, now=t + 101), "typed")     # try 2
        self.assertEqual(self.ib.deliver("dev", self.typer, now=t + 300), "idle")      # cap: stuck
        self.assertEqual(self.ib.state("dev", mid), "stuck")
        self.assertEqual(len(self.typed), 2)
        self.assertEqual([m["id"] for m in self.ib.overdue("dev")], [mid])
        self.ib.ack("dev", "[m%s] late" % mid)                                          # a late ack clears it
        self.assertEqual(self.ib.overdue("dev"), [])

    def test_waiting_for_a_busy_role_is_not_overdue_but_typed_and_untaken_is(self):
        # lead 12-22: "not confirmed after retries" fired for a message that only waited for a busy qa
        import time
        self.ready = False
        waits = self.ib.send("dev", "lead", "wait for idle")
        t = time.time() + 5000
        self.assertEqual(self.ib.deliver("dev", self.typer, now=t), "busy")
        self.assertEqual(self.ib.overdue("dev", now=t + 5000), [])
        self.ready = True
        self.assertEqual(self.ib.deliver("dev", self.typer, now=t), "typed")
        self.assertEqual([m["id"] for m in self.ib.overdue("dev", now=t + 5000)], [waits])

    def test_a_busy_role_is_not_typed_again_until_it_rests_without_acking(self):
        mid = self.ib.send("dev", "lead", "do x")
        self.ib.deliver("dev", self.typer, now=1000)
        rest = {"v": False}
        go = lambda t: self.ib.deliver("dev", self.typer, now=t, resting=lambda r: rest["v"])
        self.assertEqual(go(1500), "waiting")             # long past ack_after, but the role works: queued in Claude
        self.assertEqual(go(9000), "waiting")             # not stuck either
        rest["v"] = True
        self.assertEqual(go(9001), "waiting")             # rest just seen: the queued prompt may still become a turn
        self.assertEqual(go(9001 + hi.REST_GRACE - 1), "waiting")
        self.assertEqual(go(9001 + hi.REST_GRACE), "typed")
        self.assertEqual(len(self.typed), 2)
        self.assertEqual(self.ib.state("dev", mid), "sent")

    def test_rest_then_work_starts_the_rest_over(self):
        self.ib.send("dev", "lead", "do x")
        self.ib.deliver("dev", self.typer, now=1000)
        rest = {"v": True}
        go = lambda t: self.ib.deliver("dev", self.typer, now=t, resting=lambda r: rest["v"])
        go(1200)
        rest["v"] = False
        go(1205)
        rest["v"] = True
        self.assertEqual(go(1200 + hi.REST_GRACE), "waiting")   # rest counted from 1200+grace, not 1200
        self.assertEqual(len(self.typed), 1)

    def test_two_messages_to_a_busy_role_both_arrive_in_order_when_it_rests(self):
        a = self.ib.send("dev", "lead", "first")
        b = self.ib.send("dev", "qa", "second")
        self.ready = False
        for _ in range(3):
            self.assertEqual(self.ib.deliver("dev", self.typer), "busy")
        self.assertEqual(self.ib.overdue("dev", after=0), [])           # nothing was put to the role: no false alarm
        self.ready = True
        self.assertEqual(self.ib.deliver("dev", self.typer), "typed")
        self.ib.ack("dev", self.typed[0][1])
        self.ready = False                                               # the role works on a again: b waits, unsent
        self.assertEqual(self.ib.deliver("dev", self.typer), "busy")
        self.assertEqual(self.ib.overdue("dev", after=0), [])
        self.ready = True
        self.assertEqual(self.ib.deliver("dev", self.typer), "typed")
        self.assertEqual([t.split()[0] for _, t in self.typed], [f"[m{a}]", f"[m{b}]"])

    def test_order_one_at_a_time(self):
        a = self.ib.send("dev", "lead", "first")
        b = self.ib.send("dev", "qa", "second")
        self.ib.deliver("dev", self.typer)
        self.assertEqual(self.ib.deliver("dev", self.typer), "waiting")              # b waits for a's ack
        self.ib.ack("dev", self.typed[0][1])
        self.ib.deliver("dev", self.typer)
        self.assertEqual([t.split()[0] for _, t in self.typed], [f"[m{a}]", f"[m{b}]"])

    def test_three_queued_from_one_sender_are_one_turn_newest_carries_older_ride(self):
        a = self.ib.send("dev", "lead", "first")
        b = self.ib.send("dev", "lead", "second")
        c = self.ib.send("dev", "lead", "third")
        self.assertEqual(self.ib.deliver("dev", self.typer), "typed")
        self.assertEqual(self.ib.deliver("dev", self.typer), "waiting")              # nothing else is typed: one turn
        self.assertEqual(len(self.typed), 1)
        text = self.typed[0][1]
        self.assertTrue(text.startswith(f"[m{c}]"))
        for old in (a, b):
            self.assertIn(self.ib.path("dev", old, "msg"), text)
        self.ib.ack("dev", text)
        for i in (a, b, c):
            self.assertEqual(self.ib.state("dev", i), "acked")
        self.assertEqual(self.ib.deliver("dev", self.typer), "idle")
        self.assertEqual(len(self.typed), 1)

    def test_queued_from_two_senders_are_one_turn_each(self):
        a = self.ib.send("dev", "lead", "from lead")
        b = self.ib.send("dev", "qa", "from qa")
        self.ib.deliver("dev", self.typer)
        self.ib.ack("dev", self.typed[0][1])
        self.ib.deliver("dev", self.typer)
        self.assertEqual([t.split()[0] for _, t in self.typed], [f"[m{a}]", f"[m{b}]"])

    def test_long_body_is_a_pointer_and_fyi_rides_along(self):
        f = self.ib.send("dev", "qa", "note", kind="fyi")
        self.assertEqual(self.ib.deliver("dev", self.typer), "idle")                 # fyi alone never wakes the role
        mid = self.ib.send("dev", "lead", "line1\nline2")
        self.ib.deliver("dev", self.typer)
        text = self.typed[0][1]
        self.assertIn(f"read {self.ib.path('dev', mid, 'msg')}", text)
        self.assertIn(self.ib.path("dev", f, "msg"), text)
        self.ib.ack("dev", text)
        self.assertEqual(self.ib.state("dev", f), "acked")


    def test_a_message_already_typed_as_its_own_turn_is_not_listed_again_as_also_read(self):
        g = self.ib.send("dev", "user", "first", kind="fyi")
        hi._write(self.ib.path("dev", g, "sent"), '{"at": 1, "tries": 1, "with": []}')     # typed alone, ack not back yet
        h = self.ib.send("dev", "user", "second")
        self.ib.deliver("dev", self.typer)
        self.assertNotIn("also read", self.typed[0][1])
        self.assertIn(h, self.typed[0][1])

    def test_sweep_stale_copy(self):
        mid = self.ib.send("dev", "lead", "do x")
        box = f"[m{mid}] from lead: do x"
        self.assertEqual(self.ib.sweep("dev", box, 10), "young")
        self.assertEqual(self.ib.sweep("dev", box, 90), "enter")      # not acked: send it
        self.ib.ack("dev", box)
        self.assertEqual(self.ib.sweep("dev", box, 90), "clear")      # acked: Enter would read it twice
        self.assertEqual(self.ib.sweep("dev", "my own draft", 90), "")
        self.assertEqual(self.ib.sweep("dev", "[m123456789] not ours", 90), "")
        self.assertEqual(self.ib.sweep("dev", None, 90), "")

    def test_roles_skip_dot_folders(self):
        # a stray inbox/.hivemux (or any dot folder) is not a role
        os.makedirs(os.path.join(self.ib.root, "dev"))
        os.makedirs(os.path.join(self.ib.root, ".hivemux"))
        self.assertEqual(self.ib.roles(), ["dev"])


if __name__ == "__main__":
    unittest.main()
