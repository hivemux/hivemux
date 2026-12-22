import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import datetime, json, os, shutil, subprocess, sys, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "hivemux-worktree")
GIT = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}


def day(n):
    return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()


class WorktreeKeep(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.env = {**os.environ, **GIT, "HIVEMUX_LANG": "en", "XDG_DATA_HOME": os.path.join(self.d, "data"),
                    "HIVEMUX_WORKTREES": os.path.join(self.d, "wts"), "HIVEMUX_SCRATCH": os.path.join(self.d, "scratch")}
        self.env.pop("TMUX_PANE", None)
        self.env.pop("HIVEMUX_ROLE", None)
        self.repo = os.path.join(self.d, "proj")
        subprocess.run(["git", "init", "-q", "-b", "main", self.repo], env=self.env)
        open(os.path.join(self.repo, "a"), "w").write("1")
        subprocess.run(["git", "-C", self.repo, "add", "."], env=self.env)
        subprocess.run(["git", "-C", self.repo, "commit", "-qm", "x"], env=self.env)
        self.wt = os.path.join(self.d, "wts", "proj", "w1")
        os.makedirs(os.path.dirname(self.wt))
        subprocess.run(["git", "-C", self.repo, "worktree", "add", "-q", "-b", "wt/w1", self.wt], env=self.env)

    def run_(self, role, *a, team=None):
        env = dict(self.env, HIVEMUX_TEST="1", HIVEMUX_TEAMDIR=team or os.path.join(self.repo, ".hivemux"), **({"HIVEMUX_ROLE": role} if role else {}))
        return subprocess.run([sys.executable, BIN, "keep", *a], env=env, capture_output=True, text=True, cwd="/")

    def test_keep_needs_a_known_owner_a_date_within_30_days_and_only_the_owner_or_lead_unkeeps(self):
        self.assertEqual(self.run_("", self.wt, "--until", day(5)).returncode, 1)         # owner unknown: fails loudly
        self.assertEqual(self.run_("dev", self.wt, "--until", day(60)).returncode, 2)     # over 30 days
        r = self.run_("dev", self.wt, "--until", day(5), "--reason", "demo")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.run_("qa", self.wt, "--until", day(5)).returncode, 1)       # another role cannot take it over
        self.assertEqual(self.run_("qa", self.wt, "--off").returncode, 1)
        self.assertEqual(self.run_("dev", self.wt, "--until", day(9)).returncode, 0)      # renew
        self.assertEqual(self.run_("lead", self.wt, "--off").returncode, 0)
        self.assertEqual(self.run_("lead", self.wt, "--off").returncode, 1)               # no longer kept

    def test_another_teams_pane_cannot_renew_take_over_or_unkeep(self):
        self.assertEqual(self.run_("dev", self.wt, "--until", day(5)).returncode, 0)
        other = os.path.join(self.d, "other", ".hivemux")
        os.makedirs(other)
        for a in (("--until", day(9)), ("--off",)):
            r = self.run_("lead", self.wt, *a, team=other)       # even as "lead": not this project's team
            self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(self.run_("lead", self.wt, "--off").returncode, 0)

    def test_done_and_list_respect_a_keep_and_the_teams_own_lead_role_may_unkeep(self):
        os.makedirs(os.path.join(self.repo, ".hivemux"), exist_ok=True)
        open(os.path.join(self.repo, ".hivemux", "team.toml"), "w").write('[[role]]\nid = "boss"\nlead = true\n[[role]]\nid = "dev"\n')
        self.assertEqual(self.run_("dev", self.wt, "--until", day(5)).returncode, 0)
        env = dict(self.env, HIVEMUX_TEST="1")
        r = subprocess.run([sys.executable, BIN, "done", self.wt], env=env, capture_output=True, text=True, cwd="/")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertTrue(os.path.isdir(self.wt))
        self.assertEqual(self.run_("lead", self.wt, "--off").returncode, 1)         # "lead" is not this team's lead role
        self.assertEqual(self.run_("boss", self.wt, "--off").returncode, 0)

    def test_env_role_does_not_count_outside_tests(self):
        env = {k: v for k, v in self.env.items() if k != "HIVEMUX_TEST"}
        r = subprocess.run([sys.executable, BIN, "keep", self.wt, "--until", day(5)], env=dict(env, HIVEMUX_ROLE="lead"), capture_output=True, text=True, cwd="/")
        self.assertEqual(r.returncode, 1)

    def test_status_shows_kept_until_the_date_and_flags_it_again_after(self):
        self.run_("dev", self.wt, "--until", day(5))
        out = subprocess.run([sys.executable, BIN, "status", "--json"], env=self.env, capture_output=True, text=True, cwd="/").stdout
        row = next(r for r in json.loads(out)["worktrees"] if os.path.realpath(r["path"]) == self.wt)
        self.assertIn("kept", row["flags"])
        self.assertNotIn("ownerless", row["flags"])
        keep = os.path.join(self.d, "data", "hivemux", "worktree-keep.tsv")
        f = open(keep).read().split("\t")
        f[2] = "1"                                                                       # run out
        open(keep, "w").write("\t".join(f))
        out = subprocess.run([sys.executable, BIN, "status", "--json"], env=self.env, capture_output=True, text=True, cwd="/").stdout
        row = next(r for r in json.loads(out)["worktrees"] if os.path.realpath(r["path"]) == self.wt)
        self.assertNotIn("kept", row["flags"])


if __name__ == "__main__":
    unittest.main()
