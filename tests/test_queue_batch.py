"""Queue batching: ship at N pieces or T minutes after the last ship started, ship-now once, the status line, and the
branch cleanup that never touches the default, keep_branches or protected branches."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, subprocess, sys, tempfile, time, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bin"))
import hivemux_queue as hq


def g(d, *a):
    return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True, text=True).stdout


class BatchTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.origin = os.path.join(self.t, "origin.git")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.origin], check=True)
        self.repo = os.path.join(self.t, "repo")
        os.makedirs(self.repo)
        g(self.repo, "init", "-q", "-b", "main")
        for n in ("a.txt", "b.txt", "c.txt"):
            open(os.path.join(self.repo, n), "w").write("1\n")
        g(self.repo, "add", "."), g(self.repo, "commit", "-qm", "init")
        g(self.repo, "remote", "add", "origin", self.origin)
        g(self.repo, "push", "-q", "origin", "main")
        g(self.repo, "remote", "set-head", "origin", "main")
        self.n = 0

    def q(self, **cfg):
        cfg.setdefault("base", "main")
        cfg.setdefault("ship", "git push -q origin HEAD:main")
        return hq.Queue(self.repo, cfg, os.path.join(self.t, "tip"), log=lambda s: None)

    def put(self, q, name):
        self.n += 1
        w = os.path.join(self.t, f"w{self.n}")
        g(self.repo, "worktree", "add", "-q", "-b", f"w{self.n}", w, "main")
        open(os.path.join(w, name), "w").write(f"changed {self.n}\n")
        g(w, "add", "."), g(w, "commit", "-qm", "wip")
        q.submit(f"r{self.n}", "t", w, f"Fix: {name}")

    def test_two_wait_third_ships(self):
        q = self.q(batch=3, every=60)
        q.save_state({"last_start": int(time.time())})
        self.put(q, "a.txt"), self.put(q, "b.txt")
        self.assertEqual(q.run(), "batching 2/3")
        self.put(q, "c.txt")
        self.assertTrue(q.run().startswith("shipped"))

    def test_one_patch_after_the_time_ships(self):
        q = self.q(batch=3, every=60)
        q.save_state({"last_start": int(time.time()) - 61 * 60})
        self.put(q, "a.txt")
        self.assertTrue(q.run().startswith("shipped"))

    def test_one_patch_before_the_time_waits(self):
        q = self.q(batch=3, every=60)
        q.save_state({"last_start": int(time.time()) - 10 * 60})
        self.put(q, "a.txt")
        self.assertEqual(q.run(), "batching 1/3")

    def test_ship_now_once_and_gate_stays(self):
        q = self.q(batch=3, every=60)
        q.save_state({"last_start": int(time.time())})
        self.put(q, "a.txt")
        q.ship_now()
        self.assertTrue(q.run().startswith("shipped"))
        self.assertEqual(q.batch_cfg(), (3, 3600))
        self.assertNotIn("ship_now", q.state())
        self.put(q, "b.txt")
        self.assertEqual(q.run(), "batching 1/3")

    def test_off_ships_as_before(self):
        q = self.q()
        self.put(q, "a.txt")
        self.assertTrue(q.run().startswith("shipped"))

    def test_status_line(self):
        q = self.q(batch=3, every=60)
        last = int(time.time())
        q.save_state({"last_start": last})
        self.put(q, "a.txt"), self.put(q, "b.txt")
        self.assertIn("batching 2/3 · next ship " + time.strftime("%H:%M", time.localtime(last + 3600)), q.status_line())

    def push(self, *names):
        for n in names:
            g(self.repo, "push", "-q", "origin", f"main:refs/heads/{n}")

    def remote(self):
        out = subprocess.run(["git", "-C", self.origin, "branch", "--format=%(refname:short)"], capture_output=True, text=True).stdout
        return set(out.split())

    def test_cleanup_deletes_queue_branch_only(self):
        self.push("deploy-1", "develop", "staging")
        q = self.q(keep_branches=["develop", "staging"])
        done, refused = q.delete_branches(["deploy-1", "main", "develop", "staging"])
        self.assertEqual(done, ["deploy-1"])
        self.assertEqual(sorted(refused), ["develop", "main", "staging"])
        self.assertEqual(self.remote(), {"main", "develop", "staging"})

    def test_no_keep_list_still_keeps_default(self):
        self.push("develop")
        q = self.q()
        done, refused = q.delete_branches(["main"])
        self.assertEqual((done, refused), ([], ["main"]))
        self.assertIn("main", self.remote())

    def test_unknown_default_deletes_nothing(self):
        self.push("deploy-1")
        g(self.repo, "remote", "remove", "origin")
        g(self.repo, "remote", "add", "origin", os.path.join(self.t, "nowhere.git"))
        q = self.q()
        self.assertEqual(q.delete_branches(["deploy-1"]), ([], ["deploy-1"]))

    def test_branch_prefix_limits_what_may_go(self):
        self.push("deploy-1", "feature-x")
        q = self.q(branch_prefix="deploy-")
        done, refused = q.delete_branches(["deploy-1", "feature-x"])
        self.assertEqual((done, refused), (["deploy-1"], ["feature-x"]))

    def test_ship_lists_branch_and_it_goes_after_success(self):
        self.push("deploy-1")
        q = self.q(ship='echo deploy-1 > "$QUEUE_BRANCHES"; git push -q origin HEAD:main', keep_branches=["develop"])
        self.put(q, "a.txt")
        self.assertTrue(q.run().startswith("shipped"))
        self.assertEqual(self.remote(), {"main"})

    def test_failed_ship_keeps_branch(self):
        self.push("deploy-1")
        q = self.q(ship='echo deploy-1 > "$QUEUE_BRANCHES"; false')
        self.put(q, "a.txt")
        self.assertEqual(q.run(), "ship failed")
        self.assertIn("deploy-1", self.remote())


if __name__ == "__main__":
    unittest.main()
