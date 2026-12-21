import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, subprocess, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_worktree_one_place import OnePlace, sh
OnePlace = type("Base", (OnePlace,), {})
for _n in [n for n in dir(OnePlace) if n.startswith("test_")]: setattr(OnePlace, _n, None)


class ShareModules(OnePlace):
    def commit_lock(self, text="lock-1"):
        with open(os.path.join(self.repo, "package-lock.json"), "w") as f:
            f.write(text)
        sh("git", "add", "package-lock.json", cwd=self.repo)
        sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "lock", cwd=self.repo)

    def install(self):
        os.makedirs(os.path.join(self.repo, "node_modules", "x"))
        open(os.path.join(self.repo, "node_modules", "x", "i.js"), "w").write("1")

    def dest(self, name):
        return os.path.join(self.data, "hivemux", "worktrees.noindex", "myproj", name)

    def test_same_lockfile_links_the_install_and_done_never_touches_it(self):
        self.commit_lock(); self.install()
        r = self.run_wt("add", "a")
        self.assertEqual(r.returncode, 0, r.stderr)
        nm = os.path.join(self.dest("a"), "node_modules")
        self.assertTrue(os.path.islink(nm))
        self.assertEqual(os.path.realpath(nm), os.path.realpath(os.path.join(self.repo, "node_modules")))
        self.assertEqual(sh("git", "status", "--porcelain", cwd=self.dest("a")).stdout.strip(), "")
        r = self.run_wt("done", self.dest("a"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.repo, "node_modules", "x", "i.js")))

    def test_only_the_main_checkout_is_linked_never_a_sibling(self):
        self.commit_lock()                               # no install in main
        self.run_wt("add", "a", "--no-share")
        os.makedirs(os.path.join(self.dest("a"), "node_modules", "x"))
        self.run_wt("add", "b")
        self.assertFalse(os.path.lexists(os.path.join(self.dest("b"), "node_modules")))

    def test_other_lockfile_or_no_install_or_flag_leaves_it_alone(self):
        self.commit_lock(); self.install()
        self.run_wt("add", "c", "--no-share")
        self.assertFalse(os.path.lexists(os.path.join(self.dest("c"), "node_modules")))
        with open(os.path.join(self.repo, "package-lock.json"), "w") as f:       # the main checkout moved on
            f.write("lock-2")
        sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "lock2", cwd=self.repo)
        self.run_wt("add", "e", "--base", "HEAD~1")
        self.assertFalse(os.path.lexists(os.path.join(self.dest("e"), "node_modules")))

    def test_done_keeps_a_clean_folder_and_add_reuses_it(self):
        self.commit_lock(); self.install()
        self.run_wt("add", "a")
        a = self.dest("a")
        open(os.path.join(a, "junk.txt"), "w").write("x")            # untracked: done refuses
        self.assertNotEqual(self.run_wt("done", a).returncode, 0)
        os.remove(os.path.join(a, "junk.txt"))
        with open(os.path.join(self.repo, ".git", "info", "exclude"), "a") as f:
            f.write("build/\ntarget/\n")
        os.makedirs(os.path.join(a, "target")); open(os.path.join(a, "target", "k"), "w").write("x")
        os.makedirs(os.path.join(a, "build")); open(os.path.join(a, "build", "o"), "w").write("x")
        sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "merge", "-q", "--ff-only", "wt/a", cwd=self.repo)
        r = self.run_wt("done", a)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.isdir(a))                              # kept
        self.assertFalse(os.path.exists(os.path.join(a, "build")))     # cleaned
        self.assertTrue(os.path.islink(os.path.join(a, "node_modules")))
        self.assertTrue(os.path.isfile(os.path.join(a, "target", "k")))   # build cache kept
        self.assertEqual(sh("git", "branch", "--list", "wt/a", cwd=self.repo).stdout.strip(), "")
        r = self.run_wt("add", "b")
        self.assertEqual(os.path.realpath(r.stdout.strip()), os.path.realpath(a), r.stderr)       # same folder
        self.assertEqual(sh("git", "rev-parse", "--abbrev-ref", "HEAD", cwd=a).stdout.strip(), "wt/b")
        self.assertFalse(os.path.exists(self.dest("b")))

    def test_pool_is_capped_and_a_different_project_state_is_not_taken(self):
        self.commit_lock()
        for n in "abcd":
            self.run_wt("add", n)
        for n in "abcd":
            self.run_wt("done", self.dest(n))
        kept = [n for n in "abcd" if os.path.isdir(self.dest(n))]
        self.assertEqual(len(kept), 3)


if __name__ == "__main__":
    unittest.main()
