"""bin/hivemux_guard.py: the owner lock of a work folder (E) and the queue's merge gate (K1), judged from the command alone."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import hivemux_guard as g


def run(*a, cwd):
    return subprocess.run(a, cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


class Guard(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.main = os.path.join(self.tmp, "main")
        os.makedirs(self.main)
        run("git", "init", "-q", "-b", "main", cwd=self.main)
        run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x", cwd=self.main)
        self.wt = os.path.join(self.tmp, "wt-a")
        run("git", "worktree", "add", "-q", "-b", "wt/a", self.wt, cwd=self.main)
        self.reg = {self.wt: "dev"}
        self.q = os.path.join(self.tmp, "queue")
        self.marks = os.path.join(self.tmp, "marks")

    def until(self, secs):
        with open(os.path.join(self.q, "bypass.json"), "w") as f:
            json.dump({"until": time.time() + secs}, f)

    def bash(self, cmd, me="qa", cwd=None, cfg=None):
        d = g.judge_bash(cmd, cwd or self.main, me, self.reg, cfg or {}, self.q, self.marks)
        return d["hookSpecificOutput"]["permissionDecisionReason"] if d else None

    def test_other_role_git_in_owned_folder_is_denied_naming_owner(self):
        for c in ("git checkout main", "git reset --hard", "git stash", "git clean -fd", "git rebase main", "git switch -c x",
                  f"git -C {self.wt} checkout main", f"cd {self.wt} && git stash push -u"):
            r = self.bash(c, cwd=self.wt if "-C" not in c and "cd " not in c else self.main)
            self.assertIn("dev", r or "", c)
        self.assertIsNone(self.bash("git status", cwd=self.wt))
        self.assertIsNone(self.bash("git log -3", cwd=self.wt))
        self.assertIsNone(self.bash("git checkout -b mine", cwd=self.main))        # not registered: free

    def test_owner_may_work_in_own_folder_but_switch_with_changes_is_denied_once(self):
        self.assertIsNone(self.bash("git checkout wt/a", me="dev", cwd=self.wt))
        with open(os.path.join(self.wt, "f.txt"), "w") as f:
            f.write("x")
        first = self.bash("git checkout main", me="dev", cwd=self.wt)
        self.assertIn("uncommitted", first or "")
        self.assertIsNone(self.bash("git checkout main", me="dev", cwd=self.wt))   # same again: allowed
        self.assertIsNone(self.bash("git checkout -- f.txt", me="dev", cwd=self.wt))

    def test_write_in_other_roles_folder_is_denied(self):
        d = g.judge_write(os.path.join(self.wt, "a/b.txt"), self.main, "qa", self.reg)
        self.assertIn("dev", d["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertEqual(d["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIsNone(g.judge_write(os.path.join(self.wt, "a/b.txt"), self.main, "dev", self.reg))
        self.assertIsNone(g.judge_write(os.path.join(self.main, "x.txt"), self.main, "qa", self.reg))

    def test_merge_gate(self):
        cfg = {"merge_gate": True, "base": "origin/main"}
        for c in ("git merge wt/a", "git push origin main", "git push origin HEAD:main", "git push -f origin main", "gh pr merge 12 --squash",
                  "git push origin wt/a:refs/heads/main"):
            self.assertIn("queue submit", self.bash(c, cwd=self.main, cfg=cfg) or "", c)
        for c in ("git merge --abort", "git push origin wt/a", "git fetch", "gh pr view 12"):
            self.assertIsNone(self.bash(c, cwd=self.main, cfg=cfg), c)
        self.assertIsNone(self.bash("git merge main", me="dev", cwd=self.wt, cfg=cfg))        # merging into a work branch is fine
        self.assertIsNone(self.bash("git merge wt/a", cwd=self.main, cfg={"base": "origin/main"}))   # gate off: allowed
        self.assertIsNone(self.bash("git merge wt/a", cwd=self.main, cfg={}))

    def test_bypass_lifts_gate_for_a_while(self):
        cfg = {"merge_gate": True, "base": "main"}
        os.makedirs(self.q)
        self.until(60)
        self.assertIsNone(self.bash("git merge wt/a", cwd=self.main, cfg=cfg))
        self.until(-1)
        self.assertIn("queue submit", self.bash("git merge wt/a", cwd=self.main, cfg=cfg))

    def test_words_in_messages_are_not_commands(self):
        cfg = {"merge_gate": True, "base": "main"}
        self.assertIsNone(self.bash('echo "do not git merge main"; hivemux team send lead "git push origin main"', cwd=self.main, cfg=cfg))


if __name__ == "__main__":
    unittest.main()
