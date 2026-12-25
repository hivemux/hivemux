"""A submit shows the team's open rejects and records shown-not-linked / linked / new; another team's queue is never shown."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, sys, unittest

from tests.test_queue import QueueTest as Base


class ShownTest(Base):
    def reject(self, q, role, task, title="Fix: x"):
        d = os.path.join(q.q, "rejected")
        open(os.path.join(d, f"{role}__{task}.patch"), "w").write("x")
        open(os.path.join(d, f"{role}__{task}.msg"), "w").write(title + "\nbody\n")

    def send(self, q, role, task, **kw):
        w = self.work(role, {f"{task}.txt": "1\n2\n3\n"}, task)
        return q.submit(role, task, w, "Fix: " + task, **kw)

    def log(self, q):
        return [l.split("\t") for l in open(os.path.join(q.q, "submits.log")).read().splitlines()]

    def test_shown_with_id_title_and_hint_and_submit_goes(self):
        q = self.q()
        self.reject(q, "r2", "a1", "Fix: alpha")
        self.reject(q, "r1", "b1", "Fix: beta")
        self.assertTrue(os.path.exists(self.send(q, "r2", "c1") + ".msg"))
        self.assertEqual(q.shown, [("r1", "b1", "Fix: beta"), ("r2", "a1", "Fix: alpha")])
        text = "\n".join(q.shown_hint("r2", q.shown))
        self.assertIn("r2/a1 — Fix: alpha   → --resends a1", text)
        self.assertIn("r1/b1 — Fix: beta", text)
        self.assertNotIn("--resends b1", text)             # not the sender's piece
        self.assertIn("--new", text)
        row = self.log(q)[-1]
        self.assertEqual(row[1:4], ["r2", "c1", "shown-not-linked"])
        self.assertEqual(row[5], "r1/b1,r2/a1")

    def test_resends_is_linked_and_shows_nothing(self):
        q = self.q()
        self.reject(q, "r2", "a1")
        self.send(q, "r2", "c1", resends="a1")
        self.assertEqual(q.shown, [])
        self.assertEqual(self.log(q)[-1][3:6], ["linked", "a1", ""])

    def test_same_name_is_linked(self):
        q = self.q()
        self.reject(q, "r2", "a1")
        self.send(q, "r2", "a1")
        self.assertEqual(self.log(q)[-1][3], "linked")

    def test_new_flag_declares_new_work(self):
        q = self.q()
        self.reject(q, "r2", "a1")
        self.send(q, "r2", "c1", new=True)
        self.assertEqual(q.shown, [])
        self.assertEqual(self.log(q)[-1][3:6], ["new", "", ""])
        self.assertEqual(q.open_rejects(), [("r2", "a1")])      # still open: declared, not closed

    def test_no_open_rejects_shows_nothing(self):
        q = self.q()
        self.send(q, "r2", "c1")
        self.assertEqual((q.shown, q.shown_hint("r2", q.shown)), ([], []))
        self.assertEqual(self.log(q)[-1][3], "none")

    def test_two_teams_never_see_each_other(self):
        import hivemux_queue as hq
        q1 = self.q()
        other = os.path.join(self.t, "repo2")
        os.makedirs(other)
        import subprocess
        subprocess.run(["git", "clone", "-q", self.repo, other], check=True)
        q2 = hq.Queue(other, {"base": "main"}, os.path.join(self.t, "tip2"), log=lambda s: None)
        self.reject(q2, "r2", "z9", "Fix: other team")
        self.send(q1, "r2", "c1")
        self.assertEqual(q1.shown, [])
        self.assertEqual(self.log(q1)[-1][3:6], ["none", "", ""])
        self.assertNotIn("z9", open(os.path.join(q1.q, "submits.log")).read())


class CliShown(unittest.TestCase):
    """`queue submit` prints the shown rejects after the Queued line; --new reaches the queue"""
    def test_prints_hints_and_passes_new(self):
        import importlib.machinery, importlib.util, io, contextlib
        bin_ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
        sys.path.insert(0, bin_)
        loader = importlib.machinery.SourceFileLoader("hivemux_team_shown", os.path.join(bin_, "hivemux-team"))
        team = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(team)
        got = []

        class Q:
            shown = [("r2", "a1", "Fix: alpha")]
            shown_hint = staticmethod(lambda role, shown: ["Open rejected pieces in this team:", "  r2/a1 — Fix: alpha   → --resends a1"])
            def submit(q, role, task, d, msg, checks, resends, new): got.append((role, task, new)); return "/x/r2__" + task
        keep = (team.queue_of, team._my_pane)
        team.queue_of = lambda s: (Q(), "mine", "/x")
        team._my_pane = lambda: ""
        self.addCleanup(lambda: (setattr(team, "queue_of", keep[0]), setattr(team, "_my_pane", keep[1])))
        for extra in ([], ["--new"]):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                team.queue_cmd("mine", ["submit", "c1", "-m", "Fix: c", "--role", "r2", *extra])
            self.assertIn("r2/a1 — Fix: alpha   → --resends a1", out.getvalue())
        self.assertEqual([g[2] for g in got], [False, True])


del Base
if __name__ == "__main__":
    unittest.main()
