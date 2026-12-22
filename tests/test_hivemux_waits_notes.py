import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util, os, tempfile, time, unittest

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


if __name__ == "__main__":
    unittest.main()
