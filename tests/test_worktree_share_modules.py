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

    def test_same_lockfile_links_the_install_and_done_removes_only_the_link(self):
        self.commit_lock(); self.install()
        r = self.run_wt("add", "a")
        self.assertEqual(r.returncode, 0, r.stderr)
        nm = os.path.join(self.dest("a"), "node_modules")
        self.assertTrue(os.path.islink(nm))
        self.assertEqual(os.path.realpath(nm), os.path.realpath(os.path.join(self.repo, "node_modules")))
        self.assertEqual(sh("git", "status", "--porcelain", cwd=self.dest("a")).stdout.strip(), "")
        r = self.run_wt("done", self.dest("a"))
        self.assertFalse(os.path.exists(self.dest("a")), r.stdout + r.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.repo, "node_modules", "x", "i.js")))

    def test_a_link_is_never_linked_again(self):
        self.commit_lock(); self.install()
        self.run_wt("add", "a")
        self.run_wt("add", "b")
        self.assertEqual(os.path.realpath(os.path.join(self.dest("b"), "node_modules")), os.path.realpath(os.path.join(self.repo, "node_modules")))

    def test_other_lockfile_or_no_install_or_flag_leaves_it_alone(self):
        self.commit_lock(); self.install()
        self.run_wt("add", "c", "--no-share")
        self.assertFalse(os.path.lexists(os.path.join(self.dest("c"), "node_modules")))
        with open(os.path.join(self.repo, "package-lock.json"), "w") as f:       # the main checkout moved on
            f.write("lock-2")
        sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "lock2", cwd=self.repo)
        self.run_wt("add", "e", "--base", "HEAD~1")
        self.assertFalse(os.path.lexists(os.path.join(self.dest("e"), "node_modules")))


if __name__ == "__main__":
    unittest.main()
