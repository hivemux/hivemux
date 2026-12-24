"""S1 chains: a re-send that names any link of a chain closes the open reject the chain ended in; several parents in one re-send."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, shutil, unittest

from tests.test_queue import QueueTest as Base


class ChainTest(Base):
    def reject(self, q, role, task):
        """Put a piece straight into rejected/ the way the stacker does"""
        d = os.path.join(q.q, "rejected")
        open(os.path.join(d, f"{role}__{task}.patch"), "w").write("x")
        open(os.path.join(d, f"{role}__{task}.msg"), "w").write("Fix: x\n")

    def resend(self, q, role, task, **kw):
        w = self.work(role, {f"{task}.txt": "1\n2\n3\n"}, task)
        return q.submit(role, task, w, "Fix: " + task, **kw)

    def pieces(self, q, role="r2"):
        return q.open_rejects()

    def test_naming_the_root_closes_the_end_of_the_chain(self):
        q = self.q()
        self.reject(q, "r2", "c1")
        self.resend(q, "r2", "c2", resends="c1")          # c1 closed, c2 sent
        self.reject(q, "r2", "c2")                         # c2 comes back
        self.assertEqual(q.open_rejects(), [("r2", "c2")])
        self.resend(q, "r2", "c3", resends="c1")           # names the root, not the newest
        self.assertEqual(q.open_rejects(), [])

    def test_every_link_named_in_turn_closes_all(self):
        q = self.q()
        self.reject(q, "r2", "c1")
        self.resend(q, "r2", "c2", resends="c1")
        self.reject(q, "r2", "c2")
        self.resend(q, "r2", "c3", resends="c2")
        self.reject(q, "r2", "c3")
        self.resend(q, "r2", "c4", resends="c3")
        self.assertEqual(q.open_rejects(), [])

    def test_two_parents_in_one_resend(self):
        q = self.q()
        self.reject(q, "r2", "c1")
        self.reject(q, "r2", "c2")
        self.resend(q, "r2", "c3", resends="c1,c2")
        self.assertEqual(q.open_rejects(), [])

    def test_unlinked_sibling_stays_open(self):
        q = self.q()
        self.reject(q, "r2", "c1")
        self.reject(q, "r2", "c1b")                        # no link between the two
        self.resend(q, "r2", "c2", resends="c1")
        self.assertEqual(q.open_rejects(), [("r2", "c1b")])

    def test_unknown_or_never_rejected_name_is_loud_and_closes_nothing(self):
        q = self.q()
        self.reject(q, "r2", "c1")
        with self.assertRaises(ValueError):
            self.resend(q, "r2", "c2", resends="c1,nope")
        self.assertEqual(q.open_rejects(), [("r2", "c1")])
        self.assertFalse(os.path.exists(os.path.join(q.q, "r2__c2.patch")))

    def test_another_roles_pieces_are_not_followed(self):
        q = self.q()
        self.reject(q, "r1", "c1")
        self.reject(q, "r2", "c1")
        self.resend(q, "r2", "c2", resends="c1")
        self.reject(q, "r2", "c2")
        self.resend(q, "r2", "c3", resends="c1")
        self.assertEqual(q.open_rejects(), [("r1", "c1")])

    def test_a_name_rejected_twice_ends(self):
        q = self.q()
        self.reject(q, "r2", "c1")
        self.resend(q, "r2", "c2", resends="c1")
        self.reject(q, "r2", "c2")
        self.resend(q, "r2", "c1")                         # same name as the first: closes by name only
        self.assertEqual(q.open_rejects(), [("r2", "c2")])
        self.reject(q, "r2", "c1")
        self.resend(q, "r2", "c3", resends="c1")           # c1 -> c2 -> ... both open ones close, no loop
        self.assertEqual(q.open_rejects(), [])


del Base
if __name__ == "__main__":
    unittest.main()
