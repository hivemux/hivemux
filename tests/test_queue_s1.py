"""S1: a rejected piece stays open until a re-send names it (same name or --resends) or it is dropped with a reason."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, unittest

from tests.test_queue import QueueTest as Base, g


class RejectOpenTest(Base):
    def rejected(self):
        q = self.q()
        self.submit(q, "r1", {"a.txt": "1\nX\n3\n"}, "Fix: one")
        self.submit(q, "r2", {"a.txt": "1\nY\n3\n"}, "Fix: two", task="fix2")
        q.run()
        self.assertEqual(q.open_rejects(), [("r2", "fix2")])
        return q

    def test_notice_carries_both_commands(self):
        self.rejected()
        text = next(t for r, t in self.said if r == "r2")
        self.assertIn("--resends fix2", text)
        self.assertIn("queue drop fix2 --reason", text)

    def test_another_name_does_not_close_it(self):
        q = self.rejected()
        w = self.work("r2", {"b.txt": "B\n2\n3\n"}, "x")
        q.submit("r2", "fix2b", w, "Fix: other")
        self.assertEqual(q.open_rejects(), [("r2", "fix2")])
        self.assertIn("rejected 1", q.status_line())

    def test_same_name_closes_it(self):
        q = self.rejected()
        w = self.work("r2", {"b.txt": "B\n2\n3\n"}, "x")
        q.submit("r2", "fix2", w, "Fix: again")
        self.assertEqual(q.open_rejects(), [])
        self.assertTrue(os.path.exists(os.path.join(q.q, "rejected", "closed", "closed.log")))

    def test_resends_names_the_parent_and_a_wrong_name_is_loud(self):
        q = self.rejected()
        w = self.work("r2", {"b.txt": "B\n2\n3\n"}, "x")
        with self.assertRaises(ValueError):
            q.submit("r2", "fix2c", w, "Fix: c", resends="nope")
        self.assertEqual(q.open_rejects(), [("r2", "fix2")])
        q.submit("r2", "fix2c", w, "Fix: c", resends="fix2")
        self.assertEqual(q.open_rejects(), [])

    def test_drop_needs_a_reason_and_is_recorded(self):
        q = self.rejected()
        with self.assertRaises(ValueError):
            q.drop("r2", "fix2", " ")
        with self.assertRaises(ValueError):
            q.drop("r1", "fix2", "x")                # another role's piece
        q.drop("r2", "fix2", "superseded:fix3")
        self.assertEqual(q.open_rejects(), [])
        log = open(os.path.join(q.q, "rejected", "closed", "closed.log")).read()
        self.assertIn("dropped\tsuperseded:fix3", log)


    def test_closed_log_is_never_turned_over_so_resend_links_stay(self):
        q = self.rejected()
        cl = os.path.join(q.q, "rejected", "closed")
        os.makedirs(cl, exist_ok=True)
        log = os.path.join(cl, "closed.log")
        with open(log, "w") as f:
            f.write("1\tr2\told\tresent\tnewname\t\n")
            f.write(("9999999999\tr9\tz\tdropped\t" + "x" * 200 + "\n") * 6000)         # past the 1 MiB a log is turned over at
        q.close_reject("r2", "fix2", "dropped", "later")
        self.assertFalse(os.path.exists(log + ".1"))
        self.assertEqual(q.resent_by("r2"), {"old": {"newname"}})


del Base
if __name__ == "__main__":
    unittest.main()
