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
        dest = os.path.join(self.data, "hivemux", "worktrees", "myproj", "feat")
        self.assertEqual(os.path.realpath(r.stdout.strip()), os.path.realpath(dest))
        self.assertTrue(os.path.isfile(os.path.join(dest, ".git")))
        st = json.loads(self.run_wt("status", "--json").stdout)
        row = next(x for x in st["worktrees"] if os.path.realpath(x["path"]) == os.path.realpath(dest))
        self.assertEqual(row["project"], "myproj")
        self.assertEqual(row["flags"], [])

    def test_a_worktree_elsewhere_is_a_stray_and_adopt_moves_it(self):
        stray = os.path.join(self.tmp, "elsewhere")
        sh("git", "worktree", "add", "-q", "-b", "x", stray, cwd=self.repo)
        st = json.loads(self.run_wt("status", "--json").stdout)
        self.assertIn("stray", next(x for x in st["worktrees"] if os.path.realpath(x["path"]) == os.path.realpath(stray))["flags"])
        r = self.run_wt("adopt")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(stray))
        self.assertTrue(os.path.isdir(os.path.join(self.data, "hivemux", "worktrees", "myproj", "elsewhere")))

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
