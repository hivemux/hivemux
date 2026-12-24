import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util, os, sys, tempfile, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("hivemux_waits", os.path.join(ROOT, "bin", "hivemux_waits.py"))
hw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hw)


class WaitsReadNotes(unittest.TestCase):
    def test_waiting_and_korean_lines_found_ref_notes_skipped(self):
        now = time.mktime((2026, 1, 15, 15, 0, 0, 0, 0, -1))
        with tempfile.TemporaryDirectory() as d:
            def put(name, text):
                with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                    f.write(text)
            put("dev.md", "notes\nWaiting: lead — the review (since 14:10)\n")
            put("qa.md", "기다림: dev — 수정 (14:30 부터)\n")
            put("dev.ref.md", "Waiting: lead — ignored (since 14:00)\n")
            got = hw.waits(d, now)
        at = lambda h, m: time.mktime((2026, 1, 15, h, m, 0, 0, 0, -1))
        self.assertEqual(got, [("dev", "lead", "the review", at(14, 10)),
                               ("qa", "dev", "수정", at(14, 30))])


class WaitsLenient(unittest.TestCase):
    def notes(self, text):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "dev.md"), "w", encoding="utf-8") as f:
            f.write(text)
        return d

    def test_line_without_since_counts_from_first_seen_and_keeps_it(self):
        d = self.notes("Waiting: lead — the review\nWaiting: lead — other (since 99:99)\n")
        seen = {}
        got = hw.waits(d, 1000, seen)
        self.assertEqual([(w[1], w[2], w[3]) for w in got], [("lead", "the review", 1000), ("lead", "other", 1000)])
        again = hw.waits(d, 5000, seen)
        self.assertEqual([w[3] for w in again], [1000, 1000])

    def test_line_that_cannot_be_read_is_told_to_its_writer_once(self):
        d = self.notes("Waiting: lead\n")
        roles = [{"id": "dev", "label": "dev", "lead": False}, {"id": "lead", "label": "lead", "lead": True}]
        panes = {"dev": ("%1", "idle", 0, False)}
        out, told = hw.due(d, roles, "s", panes, {}, 100000)
        self.assertEqual(len(out), 1)
        self.assertIn("cannot read", out[0][1])
        out, told = hw.due(d, roles, "s", panes, told, 100100)
        self.assertEqual(out, [])

    def test_a_line_whose_typing_failed_can_be_put_back_to_untold(self):
        d = self.notes("Waiting: lead\n")
        roles = [{"id": "dev", "label": "dev", "lead": False}, {"id": "lead", "label": "lead", "lead": True}]
        out, told = hw.due(d, roles, "s", {"dev": ("%1", "idle", 0, False)}, {}, 100000)
        undo = told.pop("_undo")
        self.assertTrue(any(v[0] for k, v in told.items() if k.startswith("bad|")))
        told.update(undo["%1"])
        self.assertFalse(any(v[0] for k, v in told.items() if k.startswith("bad|")))
        self.assertEqual(len(hw.due(d, roles, "s", {"dev": ("%1", "idle", 0, False)}, told, 100100)[0]), 1)


class WaitsNoGuess(unittest.TestCase):
    ROLES = [{"id": "lead", "label": "lead", "lead": True}, {"id": "dev", "label": "dev", "lead": False}]

    def notes(self, text):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "dev.md"), "w", encoding="utf-8") as f:
            f.write(text)
        return d

    def test_m1_wait_on_the_user_or_nobody_wakes_nobody(self):
        for line in ("기다림: 사용자 — 봇 설치 (상황판 질문)", "Waiting: user — x", "Waiting: none", "- Waiting: (none)",
                     "Waiting: nobody — all clear", "Waiting: <role> — <what> (since HH:MM)", "**Waiting:** none"):
            d, bad = self.notes(line + "\n"), []
            self.assertEqual(hw.waits(d, 1000, {}, bad), [], line)
            self.assertEqual(bad, [], line)
            panes = {"lead": ("%1", "idle", 0, ""), "dev": ("%2", "idle", 0, "")}
            self.assertEqual(hw.due(d, self.ROLES, "s", panes, {}, 100000)[0], [], line)
            self.assertEqual(hw.fyi_due(hw.waits(d, 1000, {}), self.ROLES, "s", panes), [], line)

    def test_unknown_name_tells_the_writer_once_not_the_lead(self):
        at = time.strftime("%H:%M", time.localtime(time.time() - 3600))      # not a fixed clock time: 01:00 is in the future before 01:00
        d = self.notes(f"Waiting: ghost — a thing (since {at})\n")
        panes = {"lead": ("%1", "idle", 0, ""), "dev": ("%2", "idle", 0, "")}
        out, told = hw.due(d, self.ROLES, "s", panes, {}, time.time())
        self.assertEqual([p for p, _ in out], ["%2"])
        out, _ = hw.due(d, self.ROLES, "s", panes, told, time.time() + 4000)
        self.assertEqual(out, [])

    def test_l7_loop_is_settled_when_nothing_more_will_ever_be_said(self):
        panes = {"lead": ("%1", "idle", 0, ""), "dev": ("%2", "idle", 0, "")}
        now = time.time()
        at = time.strftime("%H:%M", time.localtime(now - 3600))      # not a fixed clock time: the test steps hours on, past midnight
        for line, rounds in ((f"Waiting: ghost — a thing (since {at})", 1), (f"Waiting: dev — me (since {at})", 0),
                             (f"Waiting: lead — a thing (since {at})", hw.TIMES)):
            d, told = self.notes(line + "\n"), {}
            if rounds:
                self.assertFalse(hw.settled(hw.waits(d, now, dict(told.get("_seen") or {})), [], self.ROLES, "s", told), line)
            for i in range(rounds):
                now += 4000
                _, told = hw.due(d, self.ROLES, "s", panes, told, now)
                told.pop("_undo", None)
            found = hw.waits(d, now, dict(told.get("_seen") or {}))
            self.assertTrue(hw.settled(found, [], self.ROLES, "s", told), line)
        d, told = self.notes(f"Waiting: lead — a thing (since {at})\n"), {}      # told once of three: not settled
        _, told = hw.due(d, self.ROLES, "s", panes, told, now)
        self.assertFalse(hw.settled(hw.waits(d, now), [], self.ROLES, "s", told))

    def test_m2_unreadable_line_waits_for_the_writer_to_rest(self):
        d = self.notes("Waiting: lead\n")
        now = 100000
        self.assertEqual(hw.due(d, self.ROLES, "s", {"dev": ("%2", "done", now - 5, "")}, {}, now)[0], [])
        self.assertEqual(len(hw.due(d, self.ROLES, "s", {"dev": ("%2", "idle", now - 700, "")}, {}, now)[0]), 1)


class WaitAnswered(unittest.TestCase):
    ROLES = [{"id": "lead", "label": "lead", "lead": True}, {"id": "dev", "label": "dev", "lead": False}]

    def test_a_message_from_the_other_role_after_the_time_answers_the_wait(self):
        now = time.time()
        since = now - 3600
        at = time.strftime("%H:%M", time.localtime(since))
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "dev.md"), "w", encoding="utf-8") as f:
            f.write(f"Waiting: lead — the review (since {at})\n")
        panes = {"lead": ("%1", "idle", 0, ""), "dev": ("%2", "idle", 0, "")}
        self.assertEqual(len(hw.due(d, self.ROLES, "s", panes, {}, now)[0]), 1)             # told without an answer
        t = int(hw.since_epoch(*at.split(":"), now))
        for replies, told in (([(t - 60, "lead", "dev")], 1),       # before the wait: no answer
                              ([(t + 60, "dev", "lead")], 1),       # the wrong way round
                              ([(t + 60, "qa", "dev")], 1),         # another role
                              ([(t + 60, "lead", "dev")], 0)):      # lead -> dev after the time: answered
            self.assertEqual(len(hw.due(d, self.ROLES, "s", panes, {}, now, replies)[0]), told, replies)


class WaitAnsweredByInbox(unittest.TestCase):
    ROLES = [{"id": "lead", "label": "lead", "lead": True}, {"id": "dev", "label": "dev", "lead": False}]

    def test_only_an_action_message_answers_a_fyi_does_not(self):
        sys.path.insert(0, os.path.join(ROOT, "bin"))
        import hivemux_inbox
        now = time.time()
        at = time.strftime("%H:%M", time.localtime(now - 3600))
        notes = tempfile.mkdtemp()
        with open(os.path.join(notes, "dev.md"), "w", encoding="utf-8") as f:
            f.write(f"Waiting: lead — the review (since {at})\n")
        panes = {"lead": ("%1", "idle", 0, ""), "dev": ("%2", "idle", 0, "")}
        for kind, told in (("fyi", 1), ("action", 0)):
            ib = hivemux_inbox.Inbox(tempfile.mkdtemp())
            ib.send("dev", "lead", "245b7a3 PASS", kind=kind)
            replies = hw.inbox_replies(ib, {"dev"})
            replies = [(max(t, int(hw.since_epoch(*at.split(":"), now)) + 60), f, to) for t, f, to in replies]     # sent after the since-time
            self.assertEqual(len(hw.due(notes, self.ROLES, "s", panes, {}, now, replies)[0]), told, kind)


class FyiDelivered(unittest.TestCase):
    ROLES = [{"id": "lead", "label": "lead", "lead": True}, {"id": "dev", "label": "dev", "lead": False}]

    def test_fyi_of_a_waiter_goes_out_when_the_receiver_rests(self):
        found = [("dev", "lead", "the review", 1)]
        rest = {"lead": ("%1", "idle", 0, "")}
        self.assertEqual(hw.fyi_due(found, self.ROLES, "p", rest), [("lead", "dev")])
        self.assertEqual(hw.fyi_due(found, self.ROLES, "p", {"lead": ("%1", "working", 0, "")}), [])
        self.assertEqual(hw.fyi_due(found, self.ROLES, "p", {"lead": ("%1", "idle", 0, "busy")}), [])

    def test_promote_turns_only_the_waiters_undelivered_fyi_into_actions(self):
        spec = importlib.util.spec_from_file_location("hivemux_inbox", os.path.join(ROOT, "bin", "hivemux_inbox.py"))
        hi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hi)
        with tempfile.TemporaryDirectory() as d:
            ib = hi.Inbox(d)
            a = ib.send("lead", "dev", "note", "fyi")
            b = ib.send("lead", "qa", "other", "fyi")
            self.assertEqual(ib.promote_fyi("lead", "dev"), [a])
            self.assertEqual([m["id"] for m in ib.waiting("lead")], [a])
            self.assertEqual([m["id"] for m in ib.waiting("lead", "fyi")], [b])
            self.assertEqual(ib.promote_fyi("lead", "dev"), [])

    def test_many_fyis_are_one_turn_the_newest_carries_the_older_and_is_not_followed_up(self):
        spec = importlib.util.spec_from_file_location("hivemux_inbox", os.path.join(ROOT, "bin", "hivemux_inbox.py"))
        hi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hi)
        with tempfile.TemporaryDirectory() as d:
            ib = hi.Inbox(d)
            a = ib.send("lead", "dev", "fyi one", "fyi"); time.sleep(0.01)
            b = ib.send("lead", "dev", "fyi two", "fyi")
            self.assertEqual(ib.promote_fyi("lead", "dev"), [b])
            typed = []
            self.assertEqual(ib.deliver("lead", lambda r, t: typed.append(t) or True, now=1e10), "typed")
            self.assertIn(ib.path("lead", a, "msg"), typed[0])          # the older rides on it
            ib.ack("lead", typed[0], now=1e10)
            self.assertEqual(ib.deliver("lead", lambda r, t: typed.append(t) or True, now=1e10 + 1), "idle")
            self.assertEqual(len(typed), 1)                              # one turn
            self.assertEqual(ib.open_items("lead"), [])                  # nothing to follow up

    def test_a_fyi_riding_on_a_typed_carrier_is_not_promoted(self):
        spec = importlib.util.spec_from_file_location("hivemux_inbox", os.path.join(ROOT, "bin", "hivemux_inbox.py"))
        hi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hi)
        with tempfile.TemporaryDirectory() as d:
            ib = hi.Inbox(d)
            ib.send("lead", "dev", "riding", "fyi"); time.sleep(0.01)
            ib.send("lead", "planner", "an action", "action")
            typed = []
            ib.deliver("lead", lambda r, t: typed.append(t) or True, now=1e10)
            self.assertEqual(ib.promote_fyi("lead", "dev"), [])          # before the carrier is acked
            ib.deliver("lead", lambda r, t: typed.append(t) or True, now=1e10 + 1)
            self.assertEqual(len(typed), 1)


if __name__ == "__main__":
    unittest.main()
