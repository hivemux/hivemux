"""Deploy records, step 2: J1 superseded, J2 close with reason, K2 base move recorded, J6 contents from git."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, subprocess, sys, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_s2", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(team)


def git(d, *a):
    return subprocess.run(["git", "-C", d, "-c", "user.name=dev1", "-c", "user.email=d@d", *a], capture_output=True, text=True).stdout.strip()


class Step2(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        git(self.d, "init", "-q", "-b", "main")
        os.makedirs(os.path.join(self.d, ".hivemux"))
        self.conf("")
        self.c0 = self.commit("start")

    def conf(self, extra):
        open(os.path.join(self.d, ".hivemux", "team.toml"), "w").write('[[role]]\nid = "lead"\nlead = true\n' + extra)

    def commit(self, msg):
        git(self.d, "commit", "-q", "--allow-empty", "-m", msg)
        return git(self.d, "rev-parse", "HEAD")

    def rels(self):
        return {r["id"]: r for r in team.deploys_of(self.d)["releases"]}

    def test_j1_newer_deploy_closes_older_open_one_and_multi_opts_out(self):
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", now=100)
        team.deploy_record(self.d, "dev", "r2", "deploy", "run", now=200)
        r = self.rels()
        self.assertEqual(r["r1"]["reason"], "superseded:r2")
        self.assertTrue(r["r1"]["closed"])
        self.assertFalse(r["r2"].get("closed"))
        self.conf('[deploy.lanes.apps]\nmulti = true\n')
        team.deploy_record(self.d, "apps", "a1", "deploy", "run", now=100)
        team.deploy_record(self.d, "apps", "a2", "deploy", "run", now=200)
        self.assertFalse(self.rels()["a1"].get("closed"))

    def test_j1_release_recorded_by_a_later_stage_done_also_closes_the_older_open_one(self):
        team.deploy_record(self.d, "dev", "r1", "merge", "done", now=100)
        team.deploy_record(self.d, "dev", "r2", "verify", "done", now=200)       # all stages at once, deploy filled in
        r = self.rels()
        self.assertEqual(r["r1"]["reason"], "superseded:r2")
        self.assertFalse(r["r2"].get("closed"))

    def test_j1_rollback_run_again_makes_the_old_release_the_live_one(self):
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", now=100)
        team.deploy_record(self.d, "dev", "r2", "deploy", "run", now=200)
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", now=300)       # rollback: r1 goes out again
        r = self.rels()
        self.assertFalse(r["r1"].get("closed"))
        self.assertEqual(r["r2"]["reason"], "superseded:r1")

    def test_labels_with_a_digit_stay_separate_items_but_ids_replace(self):
        team.deploy_record(self.d, "dev", "r1", "merge", "done", items=["P1: login redirect fix", "P1: signup crash fix", "2FA: code resend", "2FA: backup codes"], now=100)
        team.deploy_record(self.d, "dev", "r1", "merge", "done", items=["#12: first", "#12: second"], now=101)
        got = [x["text"] for x in self.rels()["r1"]["items"]]
        self.assertEqual(len([t for t in got if t[:3] in ("P1:", "2FA")]), 4)
        self.assertEqual([t for t in got if t.startswith("#12")], ["#12: second"])

    def test_j1_leaves_a_finished_release_alone(self):
        team.deploy_record(self.d, "dev", "r1", "verify", "done", now=100)
        team.deploy_record(self.d, "dev", "r2", "deploy", "run", now=200)
        self.assertFalse(self.rels()["r1"].get("closed"))

    def test_j2_close_with_reason_and_again_changes_it(self):
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", now=100)
        team.deploy_close_in(self.d, "dev", "r1", "verified")
        self.assertEqual(self.rels()["r1"]["reason"], "verified")
        team.deploy_close_in(self.d, "dev", "r1", "dropped")
        self.assertEqual(self.rels()["r1"]["reason"], "dropped")

    def test_j6_contents_are_the_first_parent_range_since_the_last_deploy(self):
        team.deploy_record(self.d, "dev", "j1", "verify", "done", commit=self.c0, now=100)
        git(self.d, "checkout", "-q", "-b", "side")
        self.commit("Fix: one")
        self.commit("Fix: two")
        git(self.d, "checkout", "-q", "main")
        git(self.d, "merge", "-q", "--no-ff", "-m", "Fix: both", "side")
        self.commit("direct")
        head = git(self.d, "rev-parse", "HEAD")
        team.deploy_record(self.d, "dev", "j2", "deploy", "done", commit=head, now=200)
        want = git(self.d, "rev-list", "--first-parent", f"{self.c0}..{head}").split()
        got = self.rels()["j2"]["contents"]
        self.assertEqual(len(got), len(want))
        self.assertEqual([i["text"] for i in got], ["Fix: both", "direct"])

    def test_j6_release_named_by_a_sha_takes_that_commit_not_the_branch_head(self):
        a = self.commit("one")
        self.commit("two")
        team.deploy_record(self.d, "dev", a[:8], "deploy", "done", now=100)
        self.assertEqual(self.rels()[a[:8]]["commit"], a)

    def test_k2_base_move_is_recorded_without_a_deploy_call(self):
        team.deploy_record(self.d, "dev", "j1", "verify", "done", commit=self.c0, now=100)
        self.assertEqual(team.deploy_follow_base(self.d), "")             # nothing moved
        head = self.commit("Fix: three")
        self.assertEqual(team.deploy_follow_base(self.d), head)
        r = self.rels()[head[:7]]
        self.assertEqual((r["commit"], r["stages"]["merge"]["state"]), (head, "done"))
        self.assertEqual([i["text"] for i in r["contents"]], ["Fix: three"])
        self.assertEqual(team.deploy_follow_base(self.d), "")             # once only

    def test_m9_k2_starts_the_lanes_follow_for_the_new_release(self):
        team.deploy_record(self.d, "dev", "j1", "verify", "done", commit=self.c0, now=100)
        team.deploy_follow_base(self.d)
        saved = team.deploy_follow_start
        got = []
        team.deploy_follow_start = lambda folder, lane, rel, sha, cmd="": got.append((lane, rel, sha)) or "w"
        self.addCleanup(setattr, team, "deploy_follow_start", saved)
        head = self.commit("Fix: five")
        team.deploy_follow_base(self.d)
        self.assertEqual(got, [("dev", head[:7], head)])

    def test_k1b_the_first_ship_on_a_lane_not_seen_yet_starts_the_follow(self):
        head = self.commit("Fix: six")
        team.deploy_record(self.d, "dev", head[:7], "merge", "done", commit=head, now=100)      # what the queue records at its ship
        saved = team.deploy_follow_start
        got = []
        team.deploy_follow_start = lambda folder, lane, rel, sha, cmd="": got.append((lane, rel)) or "w"
        self.addCleanup(setattr, team, "deploy_follow_start", saved)
        team.deploy_follow_base(self.d)
        self.assertEqual(got, [("dev", head[:7])])

    def test_m12_deploy_follow_flag_starts_the_follow_with_that_command(self):
        got = []
        keep = (team.deploy_follow_start, team.project)
        team.deploy_follow_start = lambda folder, lane, rel, sha, cmd="": got.append((lane, rel, cmd)) or "w"
        team.project = lambda s: ("s", self.d)
        self.addCleanup(lambda: (setattr(team, "deploy_follow_start", keep[0]), setattr(team, "project", keep[1])))
        team.deploy_cmd("s", ["dev", "x9", "deploy", "run", "--follow", "check-it"])
        self.assertEqual(got, [("dev", "x9", "check-it")])

    def test_k2_leaves_a_hand_record_named_by_the_head_alone(self):
        team.deploy_record(self.d, "dev", "j1", "verify", "done", commit=self.c0, now=100)
        team.deploy_follow_base(self.d)
        head = self.commit("Fix: three")
        team.deploy_record(self.d, "dev", head[:7], "merge", "done", now=200)         # by hand, no commit
        team.deploy_follow_base(self.d)
        self.assertFalse(self.rels()[head[:7]].get("auto"))
        self.commit("Fix: four")
        team.deploy_follow_base(self.d)
        self.assertFalse(self.rels()[head[:7]].get("closed"))

    def test_m7_merge_without_a_body_is_titled_by_the_merged_branch(self):
        team.deploy_record(self.d, "dev", "j1", "verify", "done", commit=self.c0, now=100)
        git(self.d, "checkout", "-q", "-b", "fix-login")
        self.commit("Fix login redirect")
        git(self.d, "checkout", "-q", "main")
        git(self.d, "merge", "-q", "--no-ff", "--no-edit", "fix-login")
        head = git(self.d, "rev-parse", "HEAD")
        team.deploy_follow_base(self.d)
        self.assertEqual([i["text"] for i in self.rels()[head[:7]]["contents"]], ["Fix login redirect"])

    def test_no_git_and_no_team_toml_are_quiet(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(team.deploy_follow_base(d), "")
            team.deploy_record(d, "dev", "r1", "deploy", "run")
            self.assertEqual(team.deploys_of(d)["releases"][0].get("contents", []), [])

    def test_fix_titles_stay_separate_items(self):
        team.deploy_record(self.d, "dev", "r1", items=["Fix: a", "Fix: b"])
        self.assertEqual(len(self.rels()["r1"]["items"]), 2)


if __name__ == "__main__":
    unittest.main()
