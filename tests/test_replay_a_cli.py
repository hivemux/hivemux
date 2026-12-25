"""The CLI wiring of replay A: `queue submit` prints the team's open rejects and takes --new; `watch add` prints the team's open fails and takes --new;
nothing of another team is printed, and each team records its own log."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import contextlib, importlib.machinery, importlib.util, io, json, os, shutil, sys, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_ra", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_team_ra", loader))
loader.exec_module(team)
from tests.test_queue import QueueTest as QBase


def out_of(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fn(*a, **k)
    return buf.getvalue()


class WatchAddCli(unittest.TestCase):
    def setUp(self):
        self.a, self.b = tempfile.mkdtemp(), tempfile.mkdtemp()
        for d in (self.a, self.b):
            self.addCleanup(shutil.rmtree, d, True)
        self.saved = {k: getattr(team, k) for k in ("role_of", "project", "load", "watch_runner")}
        team.role_of = lambda pane: None
        team.project = lambda s: (s, {"A": self.a, "B": self.b}[s])
        team.load = lambda d, **k: {"role": [{"id": "lead", "worktree": False}]}
        team.watch_runner = lambda f: None
        self.addCleanup(lambda: [setattr(team, k, v) for k, v in self.saved.items()])
        w = os.path.join(team.watch_dir(self.a)); os.makedirs(w)
        json.dump({"name": "old-smoke", "role": "lead", "on": True, "last": {"how": "fail", "line": "broke"}, "fail_since": 5}, open(os.path.join(w, "old-smoke.json"), "w"))

    def add(self, sess, name, *extra):
        return out_of(team.watch_cmd, sess, "", ["add", name, "--run", "true", "--every", "2m", *extra], rid="lead")

    def log(self, folder):
        return [l.split("\t") for l in open(os.path.join(team.team_dir(folder), "watch-adds.log")).read().splitlines()]

    def test_prints_the_open_fail_of_this_team_only(self):
        text = self.add("A", "new-smoke")
        self.assertIn("old-smoke — fail: broke   → --replaces old-smoke", text)
        self.assertEqual(self.log(self.a)[-1][2], "shown-not-linked")
        other = self.add("B", "new-smoke")
        self.assertNotIn("old-smoke", other)
        self.assertEqual(self.log(self.b)[-1][2], "none")

    def test_new_flag_is_taken_and_prints_nothing(self):
        text = self.add("A", "new-smoke", "--new")
        self.assertNotIn("old-smoke", text)
        self.assertEqual(self.log(self.a)[-1][2], "new")

    def test_usage_lists_new(self):
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stderr(io.StringIO()) as e:
                team.watch_cmd("A", "", ["bogus"])
        self.assertIn("--new", team.__doc__ or open(os.path.join(BIN, "hivemux-team")).read())

    def test_internal_queue_watch_prints_and_records_nothing(self):
        out = out_of(team.watch_add, "", "queue", "true", every="2m", until="never", rid="lead", only="A", internal=True)
        self.assertNotIn("Open failing", out)
        self.assertFalse(os.path.exists(os.path.join(team.team_dir(self.a), "watch-adds.log")))

    def test_replaces_with_new_is_refused_and_adds_nothing(self):
        with self.assertRaises(SystemExit):
            self.add("A", "new-smoke", "--replaces", "old-smoke", "--new")
        self.assertFalse(os.path.exists(os.path.join(team.watch_dir(self.a), "new-smoke.json")))
        self.assertFalse(os.path.exists(os.path.join(team.team_dir(self.a), "watch-adds.log")))

    def test_same_name_readd_with_new_stays_linked(self):
        self.add("A", "old-smoke", "--new")
        self.assertEqual(self.log(self.a)[-1][2], "linked")


class QueueSubmitCli(QBase):
    def test_submit_prints_hint_and_takes_new(self):
        q = self.q()
        d = os.path.join(q.q, "rejected")
        open(os.path.join(d, "r2__a1.patch"), "w").write("x")
        open(os.path.join(d, "r2__a1.msg"), "w").write("Fix: alpha\nbody\n")
        saved = (team.queue_of, team._my_pane, team.role_of)
        self.addCleanup(lambda: [setattr(team, n, v) for n, v in zip(("queue_of", "_my_pane", "role_of"), saved)])
        team.queue_of = lambda s: (q, "A", "/x")
        team._my_pane = lambda: ""
        w = self.work("r2", {"c1.txt": "1\n2\n3\n"}, "c1")
        text = out_of(team.queue_cmd, "A", ["submit", "c1", "-m", "Fix: c1", "--dir", w, "--role", "r2"])
        self.assertIn("r2/a1 — Fix: alpha   → --resends a1", text)
        w2 = self.work("r2", {"c2.txt": "1\n2\n3\n"}, "c2")
        text = out_of(team.queue_cmd, "A", ["submit", "c2", "-m", "Fix: c2", "--dir", w2, "--role", "r2", "--new"])
        self.assertNotIn("a1", text)
        rows = [l.split("\t") for l in open(os.path.join(q.q, "submits.log")).read().splitlines()]
        self.assertEqual([r[3] for r in rows], ["shown-not-linked", "new"])

    def test_resends_with_new_is_refused_and_queues_nothing(self):
        q = self.q()
        saved = (team.queue_of, team._my_pane)
        self.addCleanup(lambda: [setattr(team, n, v) for n, v in zip(("queue_of", "_my_pane"), saved)])
        team.queue_of = lambda s: (q, "A", "/x")
        team._my_pane = lambda: ""
        w = self.work("r2", {"c3.txt": "1\n2\n3\n"}, "c3")
        with self.assertRaises(SystemExit):
            out_of(team.queue_cmd, "A", ["submit", "c3", "-m", "Fix: c3", "--dir", w, "--role", "r2", "--resends", "a1", "--new"])
        self.assertFalse(os.path.exists(os.path.join(q.q, "submits.log")))


if __name__ == "__main__":
    unittest.main()
