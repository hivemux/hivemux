import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import hivemux_deploy_git as dg  # noqa: E402


class ContentsTest(unittest.TestCase):
    """What a release holds: merges are titled plainly, a back-merge lists what it brought, git work stays small."""

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="hivemux-dg-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.env = dict(os.environ, GIT_AUTHOR_NAME="A", GIT_AUTHOR_EMAIL="a@x", GIT_COMMITTER_NAME="A", GIT_COMMITTER_EMAIL="a@x")
        self.g("init", "-q", "-b", "main")
        self.commit("base")

    def g(self, *a):
        return subprocess.run(["git", "-C", self.d, *a], env=self.env, capture_output=True, text=True, check=True).stdout.strip()

    def commit(self, msg, fname=None):
        with open(os.path.join(self.d, fname or msg.replace(" ", "_")), "w") as f:
            f.write(msg)
        self.g("add", "-A"); self.g("commit", "-qm", msg)
        return self.g("rev-parse", "HEAD")

    def test_merge_without_a_body_takes_the_merged_branchs_subject(self):
        start = self.g("rev-parse", "HEAD")
        self.g("checkout", "-qb", "fix-login"); self.commit("Fix the login redirect")
        self.g("checkout", "-q", "main"); self.g("merge", "-q", "--no-ff", "--no-edit", "fix-login")
        got = dg.contents(self.d, start, "HEAD")
        self.assertEqual([i["text"] for i in got], ["Fix the login redirect"])

    def test_a_conflict_comment_is_not_a_title(self):
        t = dg._title("Merge branch 'b3'", "# Conflicts:\n#\tf\n", "Real subject")
        self.assertEqual(t, "Real subject")

    def test_a_back_merge_lists_the_commits_it_brought_in(self):
        self.g("checkout", "-qb", "wt/x"); self.commit("wt work")
        start = self.g("rev-parse", "HEAD")
        self.g("checkout", "-q", "main"); self.commit("main one"); self.commit("main two")
        self.g("checkout", "-q", "wt/x"); self.g("merge", "-q", "--no-edit", "main")
        got = dg.contents(self.d, start, "HEAD")
        self.assertEqual([i["text"] for i in got], ["main one", "main two"])

    def test_the_merged_branch_lookup_is_one_git_call_for_many_merges(self):
        start = self.g("rev-parse", "HEAD")
        for i in range(6):
            self.g("checkout", "-qb", "b%d" % i, "main"); self.commit("work %d" % i)
            self.g("checkout", "-q", "main"); self.g("merge", "-q", "--no-ff", "--no-edit", "b%d" % i)
        calls = []
        real = dg.git
        with mock.patch.object(dg, "git", side_effect=lambda *a, **k: calls.append(a[1:]) or real(*a, **k)):
            got = dg.contents(self.d, start, "HEAD")
        self.assertEqual(len(got), 6)
        self.assertLessEqual(len([c for c in calls if c[0] == "log"]), 2)

    def test_only_the_last_limit_entries_get_a_lookup(self):
        start = self.g("rev-parse", "HEAD")
        for i in range(4):
            self.g("checkout", "-qb", "c%d" % i, "main"); self.commit("c work %d" % i)
            self.g("checkout", "-q", "main"); self.g("merge", "-q", "--no-ff", "--no-edit", "c%d" % i)
        got = dg.contents(self.d, start, "HEAD", limit=2)
        self.assertEqual([i["text"] for i in got], ["c work 2", "c work 3"])


if __name__ == "__main__":
    unittest.main()
