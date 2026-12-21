"""Review of d4e02cb (lead): H1 hook never dies, M1 order by went-out, M2 lane, M3 fold, M4 trim, M5 stage names, M7 merge titles, L1 back, L4."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_deploy_step2 import Step2 as Base, team, git


class Review(Base):
    def test_h1_lane_without_merge_stage_does_not_raise_and_moves_seen(self):
        team.deploy_record(self.d, "release", "v1", "commit", "done", stages="commit,push,tap,website", commit=self.c0)
        self.assertEqual(team.deploy_follow_safe(self.d), "")
        self.commit("next")
        self.assertEqual(team.deploy_follow_safe(self.d), "")
        self.assertEqual(len(team.deploys_of(self.d)["releases"]), 1)
        self.assertEqual(team.deploys_of(self.d)["seen"]["release"], git(self.d, "rev-parse", "HEAD"))

    def test_m1_rollback_reopens_and_hotfix_does_not_close_the_big_one(self):
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", now=100)
        team.deploy_record(self.d, "dev", "r2", "deploy", "run", now=200)
        team.deploy_record(self.d, "dev", "r1", "deploy", "fail", now=250)
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", now=300)
        r = self.rels()
        self.assertFalse(r["r1"].get("closed"))
        self.assertEqual(r["r2"]["reason"], "superseded:r1")
        a = self.commit("big")
        git(self.d, "checkout", "-q", "-b", "h", self.c0)
        b = self.commit("hot")
        git(self.d, "checkout", "-q", "main")
        team.deploy_record(self.d, "dev", "big", "commit", "done", commit=a, now=400)
        team.deploy_record(self.d, "dev", "hot", "deploy", "run", commit=b, now=500)
        self.assertFalse(self.rels()["big"].get("closed"))

    def test_m2_follow_uses_the_queue_lane(self):
        self.conf('[queue]\nlane = "dev"\n')
        team.deploy_record(self.d, "dev", "j1", "verify", "done", commit=self.c0, now=100)
        head = self.commit("x")
        team.deploy_follow_base(self.d)
        self.assertEqual({r["lane"] for r in team.deploys_of(self.d)["releases"]}, {"dev"})

    def test_m3_new_auto_record_folds_older_ones_and_knob_turns_it_off(self):
        team.deploy_record(self.d, "dev", "j1", "verify", "done", commit=self.c0, now=100)
        h1 = self.commit("one")
        team.deploy_follow_base(self.d)
        h2 = self.commit("two")
        team.deploy_follow_base(self.d)
        r = self.rels()
        self.assertEqual(r[h1[:7]]["reason"], "superseded:" + h2[:7])
        self.assertFalse(r[h2[:7]].get("closed"))
        self.conf('[deploy]\nfollow = false\n')
        self.commit("three")
        self.assertEqual(team.deploy_follow_base(self.d), "")

    def test_m3_a_release_going_out_closes_the_auto_record_of_its_commit(self):
        team.deploy_record(self.d, "dev", "j1", "verify", "done", commit=self.c0, now=100)
        h = self.commit("one")
        team.deploy_follow_base(self.d)
        team.deploy_record(self.d, "dev", "v2", "deploy", "done", commit=h, now=200)
        self.assertTrue(self.rels()[h[:7]].get("closed"))

    def test_m4_trim_keeps_the_last_deployed(self):
        team.deploy_record(self.d, "dev", "v1", "verify", "done", commit=self.c0, now=100)
        for i in range(team.DEPLOY_KEEP + 5):
            team.deploy_record(self.d, "dev", f"m{i}", "merge", "done", now=200 + i)
        self.assertIn("v1", self.rels())

    def test_m5_stage_names_any_case_and_out_knob(self):
        st = "Build,Deploy,Verify"
        team.deploy_record(self.d, "dev", "r1", "Deploy", "run", stages=st, now=100)
        team.deploy_record(self.d, "dev", "r2", "Deploy", "run", now=200)
        self.assertTrue(self.rels()["r1"].get("closed"))
        self.assertEqual(team.deploy_out_stage(["build", "release"], {"out": "Release"}), "release")
        self.assertEqual(team.deploy_out_stage(["commit", "push"], {}), "")

    def test_m7_merge_commit_titles_and_owner(self):
        git(self.d, "checkout", "-q", "-b", "fix-login")
        self.commit("wip")
        git(self.d, "checkout", "-q", "main")
        git(self.d, "merge", "-q", "--no-ff", "-m", "Merge pull request #12 from org/fix-login\n\nFix: login loop", "fix-login")
        head = git(self.d, "rev-parse", "HEAD")
        team.deploy_record(self.d, "dev", "j1", "verify", "done", commit=self.c0, now=100)
        team.deploy_record(self.d, "dev", "j2", "deploy", "done", commit=head, now=200)
        self.assertEqual([i["text"] for i in self.rels()["j2"]["contents"]], ["Fix: login loop (#12)"])

    def test_l1_backward_move_records_nothing(self):
        team.deploy_record(self.d, "dev", "j1", "verify", "done", commit=self.c0, now=100)
        self.commit("one")
        team.deploy_follow_base(self.d)
        git(self.d, "reset", "-q", "--hard", self.c0)
        self.assertEqual(team.deploy_follow_base(self.d), "")
        self.assertEqual(len(team.deploys_of(self.d)["releases"]), 2)

    def test_l4_numbered_label_is_an_id(self):
        team.deploy_record(self.d, "dev", "r1", items=["#12: login fix"])
        team.deploy_record(self.d, "dev", "r1", holds=["#12: login fix (waiting)"])
        self.assertEqual(len(self.rels()["r1"]["items"]), 1)


for n in list(vars(Base)):
    if n.startswith("test_"):
        setattr(Review, n, None)

if __name__ == "__main__":
    unittest.main()
