# coding: utf-8
"""A refused `git merge --ff-only` on the base branch used to leave the work tree moved (git updates it before the ref hook runs):
the Claude hook now asks the main gate first, so a refusal changes nothing"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, unittest
from tests.test_main_gate import Base, T, git
import hivemux_guard as GU
import hivemux_gate as G


class Pre(Base):
    def judge(self, m, cmd):
        return GU.judge_bash(cmd, m, "dev", {}, {}, os.path.join(m, ".hivemux", "queue"), os.path.join(m, ".hivemux", "run", "guard"),
                             gate_on=True, main_check=lambda d, new: T._main_pre_check(m, d, new))

    def test_refused_before_git_runs_and_tree_is_untouched(self):
        m = self.make("a")
        h = self.commit_on(m, "bin/x", "1")
        d = self.judge(m, f"git merge --ff-only {h}")
        self.assertEqual(d["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn(h[:12], d["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertFalse(os.path.exists(os.path.join(m, "bin", "x")))
        self.assertEqual(git(m, "status", "--porcelain").stdout.strip(), "")
        self.assertNotIn("reset --hard", d["hookSpecificOutput"]["permissionDecisionReason"])   # nothing moved: no undo hint

    def test_reset_hard_to_an_unapproved_commit_is_refused_too(self):
        m = self.make("a")
        h = self.commit_on(m, "bin/x", "1")
        self.assertTrue(self.judge(m, f"git reset --hard {h}"))
        self.assertIsNone(self.judge(m, "git reset --hard HEAD"))   # same tip: nothing moves

    def test_pass_and_go_let_it_through(self):
        m = self.make("a")
        h = self.commit_on(m, "bin/x", "1")
        td = os.path.join(m, ".hivemux")
        G.add_record(td, "pass", h, "qa"); G.add_record(td, "go", h, "lead")
        self.assertIsNone(self.judge(m, f"git merge --ff-only {h}"))

    def test_other_branch_and_docs_only_are_not_asked(self):
        m = self.make("a")
        h = self.commit_on(m, "docs/n.md")
        self.assertIsNone(self.judge(m, f"git merge --ff-only {h}"))       # docs exempt
        h2 = self.commit_on(m, "bin/y")
        git(m, "checkout", "-q", "-b", "side")
        self.assertIsNone(self.judge(m, f"git merge --ff-only {h2}"))      # not on the base branch

    def test_git_dash_C_from_another_folder_and_message_after_the_commit(self):
        m = self.make("a")
        h = self.commit_on(m, "bin/x", "1")
        other = os.path.dirname(m)
        for cmd in (f"git -C {m} merge --ff-only {h}", f"git -C {m} reset --hard {h}",
                    f"git merge --no-ff {h} -m 'msg here'", f"git merge {h} -m msg", f"git merge -m msg {h}"):
            cwd = other if "-C" in cmd else m
            d = GU.judge_bash(cmd, cwd, "dev", {}, {}, os.path.join(m, ".hivemux", "queue"), os.path.join(m, ".hivemux", "run", "guard"),
                              gate_on=True, main_check=lambda d, new: T._main_pre_check(m, d, new))
            self.assertTrue(d, cmd)
        self.assertFalse(os.path.exists(os.path.join(m, "bin", "x")))

    def test_gate_off_asks_nothing(self):
        m = self.make("a", on=False)
        h = self.commit_on(m, "bin/x")
        self.assertIsNone(self.judge(m, f"git merge --ff-only {h}"))


if __name__ == "__main__":
    unittest.main()
