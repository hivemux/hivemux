"""The integration queue: stack order, conflicts, test culprit, role checks, ship backoff (real temp git repo, fake commands)."""
import shutil, os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, subprocess, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bin"))
import hivemux_queue as hq


def g(d, *a):
    return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True, text=True).stdout


class QueueTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.repo = os.path.join(self.t, "repo")
        os.makedirs(self.repo)
        g(self.repo, "init", "-q", "-b", "main")
        for n in ("a.txt", "b.txt"):
            open(os.path.join(self.repo, n), "w").write("1\n2\n3\n")
        g(self.repo, "add", "."), g(self.repo, "commit", "-qm", "init")
        self.said, self.stages = [], []

    def q(self, **cfg):
        cfg.setdefault("base", "main")
        return hq.Queue(self.repo, cfg, os.path.join(self.t, "tip"), say=lambda r, t, *a: self.said.append((r, t)),
                        deploy=lambda *a, **k: self.stages.append(a[1:3]), log=lambda s: None)

    def work(self, role, edits, msg):
        w = os.path.join(self.t, role)
        if not os.path.isdir(w):
            g(self.repo, "worktree", "add", "-q", "-b", role, w, "main")
        for n, text in edits.items():
            open(os.path.join(w, n), "w").write(text)
        g(w, "add", "."), g(w, "commit", "-qm", "wip")
        return w

    def submit(self, q, role, edits, msg, checks=(), task="t1"):
        w = self.work(role, edits, msg)
        q.submit(role, task, w, msg, checks)
        os.utime(os.path.join(q.q, f"{role}__{task}.msg"), (len(self.said) + os.path.getmtime(q.q),) * 2)

    def test_stack_ship_and_checks(self):
        q = self.q(test="true", ship="echo shipped > $QUEUE_TIP.shipped; true", ready="echo build-9", qa=["qa"], trailer="Co-Authored-By: X")
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a", ["test \"$BUILD\" = build-9"])
        self.submit(q, "r2", {"b.txt": "B\n2\n3\n"}, "Fix: b\n\nbody\nCo-Authored-By: me", ["false"])
        out = q.run()
        self.assertEqual(out, "shipped build-9")
        log = g(q.tip, "log", "--format=%s|%an|%b", "-2")
        self.assertIn("Fix: b|r2", log)
        self.assertIn("Fix: a|r1", log)
        self.assertNotIn("Co-Authored-By: me", log)
        self.assertEqual(len(os.listdir(os.path.join(q.q, "done"))), 4)
        # r2's check failed -> r2 and qa told; r1 not told of failure
        self.assertTrue(any(r == "r2" and "check of t1 failed" in t for r, t in self.said))
        self.assertFalse(any(r == "r1" and "failed" in t for r, t in self.said))
        self.assertIn("deploy", [s[1] for s in self.stages])

    def test_conflict_is_rejected(self):
        q = self.q()
        self.submit(q, "r1", {"a.txt": "1\nX\n3\n"}, "Fix: one")
        self.submit(q, "r2", {"a.txt": "1\nY\n3\n"}, "Fix: two")
        self.assertTrue(q.run().startswith("shipped"))
        self.assertTrue(os.path.exists(os.path.join(q.q, "rejected", "r2__t1.patch")))
        self.assertTrue(any(r == "r2" and "rejected" in t for r, t in self.said))
        self.assertEqual(g(q.tip, "log", "--format=%s", "main..HEAD").split(), ["Fix:", "one"])

    def test_test_failure_pulls_culprit(self):
        q = self.q(test="! grep -q BAD b.txt")
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: ok")
        self.submit(q, "r2", {"b.txt": "BAD\n"}, "Fix: bad")
        self.assertTrue(q.run().startswith("shipped"))
        self.assertTrue(os.path.exists(os.path.join(q.q, "rejected", "r2__t1.patch")))
        self.assertTrue(any(r == "r2" and "pulled" in t for r, t in self.said))
        self.assertFalse(any(r == "r1" for r, t in self.said))

    def test_ship_failure_backs_off(self):
        q = self.q(ship="echo nope; false", qa=["qa"])
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a")
        self.assertEqual(q.run(), "ship failed")
        self.assertEqual(q.run(), "waiting after a failed ship")
        self.assertTrue(any(r == "qa" and "failed" in t for r, t in self.said))
        self.assertIn("FAILED", q.status_line())
        self.assertTrue(os.path.exists(os.path.join(q.q, "r1__t1.msg")))   # stays queued

    def test_generated_files_left_out_then_regenerated(self):
        open(os.path.join(self.repo, "gen.txt"), "w").write("1\n2\n3\n")
        g(self.repo, "add", "."), g(self.repo, "commit", "-qm", "gen")
        q = self.q(generated=["none/*", "gen.*"], regen="cat a.txt b.txt > gen.txt; echo cache > stray.log", trailer="Co-Authored-By: X")
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n", "gen.txt": "stale r1\n"}, "Fix: a")
        self.submit(q, "r2", {"b.txt": "B\n2\n3\n", "gen.txt": "stale r2\n"}, "Fix: b")
        self.assertTrue(q.run().startswith("shipped"))
        self.assertEqual(g(q.tip, "log", "--format=%s", "main..HEAD").splitlines(), ["Regenerate generated files", "Fix: b", "Fix: a"])
        self.assertEqual(open(os.path.join(q.tip, "gen.txt")).read(), "1\n2\nA\nB\n2\n3\n")
        self.assertEqual(g(q.tip, "show", "--name-only", "--format=", "HEAD").split(), ["gen.txt"])   # stray.log not taken
        self.assertEqual(g(q.tip, "diff", "--name-only", "HEAD~2", "HEAD~1").split(), ["b.txt"])
        self.assertIn("Co-Authored-By: X", g(q.tip, "log", "-1", "--format=%b"))
        self.assertFalse(any("rejected" in t or "pulled" in t for r, t in self.said))

    def test_failing_regen_pulls_culprit(self):
        q = self.q(regen="! grep -q BAD b.txt")
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: ok")
        self.submit(q, "r2", {"b.txt": "BAD\n"}, "Fix: bad")
        self.assertTrue(q.run().startswith("shipped"))
        self.assertTrue(os.path.exists(os.path.join(q.q, "rejected", "r2__t1.patch")))

    def test_ship_blame_needs_the_whole_path(self):
        q = self.q(ship='echo "npm ERR! enoent node_modules/left-pad/package.json"; false', qa=["qa"])
        self.submit(q, "r1", {"package.json": "{}\n"}, "Fix: deps")
        self.submit(q, "r2", {"b.txt": "B\n2\n3\n"}, "Fix: b")
        self.assertEqual(q.run(), "ship failed")
        self.assertEqual(os.listdir(os.path.join(q.q, "rejected")), [])
        # a path given as ./ or under the tip's absolute path still names the piece
        self.assertIsNotNone(q.named([{"files": ["b.txt"]}], "./b.txt:1: error"))
        self.assertIsNotNone(q.named([{"files": ["b.txt"]}], f"{q.tip}/b.txt: error"))
        self.assertIsNone(q.named([{"files": ["b.txt"]}], "sub/b.txt: error"))

    def test_ship_that_moved_the_base_pulls_nothing(self):
        q = self.q(sync="true", ship='git update-ref refs/heads/main HEAD; if grep -q BAD b.txt; then echo "error: b.txt"; exit 1; fi', qa=["qa"])
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: ok")
        self.submit(q, "r2", {"b.txt": "BAD\n"}, "Fix: bad")
        self.assertEqual(q.run(), "ship failed")
        self.assertEqual(os.listdir(os.path.join(q.q, "rejected")), [])
        self.assertTrue(any(r == "r2" and "may be live already" in t for r, t in self.said))
        self.assertFalse(any(r == "r1" for r, t in self.said))

    def test_generated_glob_without_slash_matches_any_depth(self):
        os.makedirs(os.path.join(self.repo, "web"))
        for n in ("lock.json", "web/lock.json"):
            open(os.path.join(self.repo, n), "w").write("0\n")
        g(self.repo, "add", "."), g(self.repo, "commit", "-qm", "locks")
        q = self.q(generated="lock.json", regen="echo new > lock.json; echo new > web/lock.json; echo x > stray")
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n", "lock.json": "r1\n", "web/lock.json": "r1\n"}, "Fix: a")
        self.assertTrue(q.run().startswith("shipped"))
        self.assertEqual(g(q.tip, "diff", "--name-only", "HEAD~2", "HEAD~1").split(), ["a.txt"])
        self.assertEqual(sorted(g(q.tip, "show", "--name-only", "--format=", "HEAD").split()), ["lock.json", "web/lock.json"])

    def test_ship_failure_on_a_piece_file_ships_the_rest(self):
        q = self.q(sync="true", ship='if grep -q BAD b.txt; then echo "error: b.txt line 1"; exit 1; fi', qa=["qa"])
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: ok")
        self.submit(q, "r2", {"b.txt": "BAD\n"}, "Fix: bad")
        self.assertTrue(q.run().startswith("shipped"))
        self.assertTrue(os.path.exists(os.path.join(q.q, "rejected", "r2__t1.patch")))
        self.assertTrue(os.path.exists(os.path.join(q.q, "done", "r1__t1.patch")))
        self.assertTrue(any(r == "r2" and "shipping failed" in t for r, t in self.said))
        self.assertEqual(g(q.tip, "log", "--format=%s", "main..HEAD").splitlines(), ["Fix: ok"])

    def test_ship_failure_naming_several_pieces_waits(self):
        q = self.q(ship="echo uploading a.txt b.txt; false", qa=["qa"])
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a")
        self.submit(q, "r2", {"b.txt": "B\n2\n3\n"}, "Fix: b")
        self.assertEqual(q.run(), "ship failed")
        self.assertEqual(os.listdir(os.path.join(q.q, "rejected")), [])

    def test_submit_rejects_dirty_or_empty(self):
        q = self.q()
        w = self.work("r1", {"a.txt": "1\n2\nA\n"}, "x")
        open(os.path.join(w, "a.txt"), "w").write("dirty")
        with self.assertRaises(ValueError):
            q.submit("r1", "t1", w, "Fix: a")
        g(w, "checkout", "."); 
        w2 = os.path.join(self.t, "r9")
        g(self.repo, "worktree", "add", "-q", "-b", "r9", w2, "main")
        with self.assertRaises(ValueError):
            q.submit("r9", "t1", w2, "Fix: a")

    def test_idle(self):
        self.assertEqual(self.q().run(), "idle")


if __name__ == "__main__":
    unittest.main()
