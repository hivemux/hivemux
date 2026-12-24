import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json, os, subprocess, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WT = os.path.join(HERE, "..", "bin", "hivemux-worktree")


def sh(*a, cwd=None, env=None):
    return subprocess.run(a, cwd=cwd, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)


class OnePlace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.repo = os.path.join(self.tmp, "proj")
        os.makedirs(self.repo)
        for c in (["git", "init", "-q", "-b", "main"], ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x"]):
            sh(*c, cwd=self.repo)
        self.data = os.path.join(self.tmp, "data")
        os.makedirs(os.path.join(self.data, "hivemux"))
        with open(os.path.join(self.data, "hivemux", "folders.tsv"), "w") as f:
            f.write(f"myproj\t{self.repo}\n")
        self.scratch = os.path.join(self.tmp, "scratch")
        self.env = {**os.environ, "XDG_DATA_HOME": self.data, "HIVEMUX_SCRATCH": self.scratch, "HIVEMUX_LANG": "en", "TMUX_PANE": ""}
        self.env.pop("HIVEMUX_WORKTREES", None)

    def run_wt(self, *a, cwd=None):
        return sh("python3", WT, *a, cwd=cwd or self.repo, env=self.env)

    def test_add_puts_it_in_the_one_place_and_status_shows_it(self):
        r = self.run_wt("add", "feat")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        dest = os.path.join(self.data, "hivemux", "worktrees.noindex", "myproj", "feat")
        self.assertEqual(os.path.realpath(r.stdout.strip()), os.path.realpath(dest))
        self.assertTrue(os.path.isfile(os.path.join(dest, ".git")))
        st = json.loads(self.run_wt("status", "--json").stdout)
        row = next(x for x in st["worktrees"] if os.path.realpath(x["path"]) == os.path.realpath(dest))
        self.assertEqual(row["project"], "myproj")
        self.assertEqual(row["flags"], [])

    def test_add_help_and_unknown_options_make_no_worktree(self):
        made = lambda: set(os.listdir(os.path.join(self.data, "hivemux", "worktrees.noindex", "myproj"))) if os.path.isdir(os.path.join(self.data, "hivemux", "worktrees.noindex", "myproj")) else set()
        for flag in ("--help", "-h"):
            r = self.run_wt("add", flag)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertIn("hivemux worktree add", r.stdout)
        r = self.run_wt("add", "--bogus")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--bogus", r.stdout)
        r = self.run_wt("add", "ok1", "--nope")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(made(), set())
        self.assertNotIn("wt/--help", sh("git", "branch", "--list", cwd=self.repo).stdout)

    def _origin(self):
        c = lambda *a: sh("git", "-c", "user.name=t", "-c", "user.email=t@t", *a, cwd=self.repo)
        c("update-ref", "refs/remotes/origin/main", "HEAD")
        c("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        return c

    def _subjects(self, r):
        return sh("git", "log", "--format=%s", cwd=r.stdout.strip().splitlines()[-1]).stdout

    def test_add_keeps_local_commits_and_warns_when_diverged(self):
        c = self._origin()
        # origin moves on (a commit only the remote has), local feat has its own
        c("checkout", "-q", "-b", "feat")
        c("commit", "-q", "--allow-empty", "-m", "featwork")
        tree = c("rev-parse", "main^{tree}").stdout.strip()
        new = c("commit-tree", tree, "-p", "main", "-m", "remotework").stdout.strip()
        c("update-ref", "refs/remotes/origin/main", new)
        r = self.run_wt("add", "plain")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("featwork", self._subjects(r))
        self.assertIn("behind", r.stderr)
        self.assertIn("base: HEAD", r.stderr)

    def test_add_starts_from_remote_default_when_head_is_only_stale(self):
        c = self._origin()
        tree = c("rev-parse", "main^{tree}").stdout.strip()
        new = c("commit-tree", tree, "-p", "main", "-m", "remotework").stdout.strip()
        c("update-ref", "refs/remotes/origin/main", new)
        r = self.run_wt("add", "stale")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("remotework", self._subjects(r))
        self.assertIn("base: origin/main", r.stderr)

    def test_a_worktree_elsewhere_is_a_stray_and_adopt_moves_it(self):
        stray = os.path.join(self.tmp, "elsewhere")
        sh("git", "worktree", "add", "-q", "-b", "x", stray, cwd=self.repo)
        st = json.loads(self.run_wt("status", "--json").stdout)
        self.assertIn("stray", next(x for x in st["worktrees"] if os.path.realpath(x["path"]) == os.path.realpath(stray))["flags"])
        r = self.run_wt("adopt")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(stray))
        self.assertTrue(os.path.isdir(os.path.join(self.data, "hivemux", "worktrees.noindex", "myproj", "elsewhere")))

    def test_noindex_moves_idle_old_worktrees_and_work_and_leaves_links(self):
        old = os.path.join(self.data, "hivemux", "worktrees", "myproj", "a")
        role = os.path.join(self.data, "hivemux", "worktrees", "myproj", "team-dev")
        os.makedirs(os.path.dirname(old))
        sh("git", "worktree", "add", "-q", "-b", "wt/a", old, cwd=self.repo)
        sh("git", "worktree", "add", "-q", "-b", "team/dev", role, cwd=self.repo)
        os.makedirs(os.path.join(self.repo, ".hivemux", "work", "dev"))
        open(os.path.join(self.repo, ".hivemux", "work", "dev", "n.md"), "w").write("x")
        st = json.loads(self.run_wt("status", "--json").stdout)
        self.assertNotIn("stray", next(x for x in st["worktrees"] if os.path.realpath(x["path"]) == os.path.realpath(old))["flags"])
        r = self.run_wt("noindex")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        new = os.path.join(self.data, "hivemux", "worktrees.noindex", "myproj", "a")
        self.assertTrue(os.path.isfile(os.path.join(new, ".git")))
        self.assertTrue(os.path.islink(old) and os.path.realpath(old) == os.path.realpath(new))
        self.assertTrue(os.path.isdir(role) and not os.path.islink(role), r.stdout)      # a role's own stays
        self.assertTrue(os.path.islink(os.path.join(self.repo, ".hivemux", "work")))
        self.assertEqual(open(os.path.join(self.repo, ".hivemux", "work", "dev", "n.md")).read(), "x")
        self.assertTrue(os.path.isdir(os.path.join(self.repo, ".hivemux", "work.noindex", "dev")))
        self.assertEqual(self.run_wt("noindex").returncode, 0)                            # again: nothing breaks

    def test_noindex_leaves_one_something_runs_in(self):
        old = os.path.join(self.data, "hivemux", "worktrees", "myproj", "busy")
        os.makedirs(os.path.dirname(old))
        sh("git", "worktree", "add", "-q", "-b", "wt/busy", old, cwd=self.repo)
        p = subprocess.Popen(["sleep", "30"], cwd=old)
        try:
            time.sleep(0.5)
            r = self.run_wt("noindex")
            self.assertTrue(os.path.isfile(os.path.join(old, ".git")) and not os.path.islink(old), r.stdout)
        finally:
            p.kill()

    def test_done_through_the_old_link_removes_the_link_too(self):
        old = os.path.join(self.data, "hivemux", "worktrees", "myproj", "gone")
        os.makedirs(os.path.dirname(old))
        sh("git", "worktree", "add", "-q", "-b", "wt/gone", old, cwd=self.repo)
        self.assertEqual(self.run_wt("noindex").returncode, 0)
        self.assertTrue(os.path.islink(old))
        r = self.run_wt("done", old)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.lexists(old), "dangling link left")
        self.assertFalse(os.path.exists(os.path.join(self.data, "hivemux", "worktrees.noindex", "myproj", "gone")))

    def test_noindex_work_exit_code_tells_a_failed_move(self):
        hm = os.path.join(self.repo, ".hivemux")
        os.makedirs(os.path.join(hm, "work"))
        os.chmod(hm, 0o500)                         # cannot rename inside it
        try:
            self.assertEqual(self.run_wt("noindex-work", self.repo).returncode, 1)
        finally:
            os.chmod(hm, 0o700)
        self.assertEqual(self.run_wt("noindex-work", self.repo).returncode, 0)
        self.assertEqual(self.run_wt("noindex-work", self.repo).returncode, 0)          # already a link: nothing to do

    def test_a_team_role_worktree_is_never_swept(self):
        old = os.path.join(self.repo, ".hivemux", "worktrees", "dev")
        sh("git", "worktree", "add", "-q", "-b", "team/dev", old, cwd=self.repo)
        r = self.run_wt("sweep")
        self.assertTrue(os.path.isdir(old), r.stdout)

    def test_scratch_sweep_removes_only_idle_sessions(self):
        for sid, age in (("old-sid", 10), ("new-sid", 0)):
            d = os.path.join(self.scratch, "-proj", sid, "scratchpad")
            os.makedirs(d)
            open(os.path.join(d, "f"), "w").write("x" * 10)
            t = time.time() - age * 86400
            for p in (os.path.join(d, "f"), d, os.path.dirname(d)):
                os.utime(p, (t, t))
        r = self.run_wt("scratch", "sweep", "--days", "3")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.scratch, "-proj", "old-sid")))
        self.assertTrue(os.path.isdir(os.path.join(self.scratch, "-proj", "new-sid")))


if __name__ == "__main__":
    unittest.main()
