"""Review of d4e02cb (lead): H1 hook never dies, M1 order by went-out, M2 lane, M3 fold, M4 trim, M5 stage names, M7 merge titles, L1 back, L4."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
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
        self.assertEqual(team.deploy_out_stage(["commit", "push"], {}), "push")
        self.assertEqual(team.deploy_out_stage(["commit", "push"], {}, strict=True), "")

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

class NReview(Base):
    def rel(self, lane, rid):
        return next(x for x in team.deploys_of(self.d)["releases"] if x["lane"] == lane and x["id"] == rid)

    def test_n_m2_late_done_progress_and_repeat_do_not_reopen_an_older_release(self):
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", now=100)
        team.deploy_record(self.d, "dev", "r2", "deploy", "run", now=200)
        team.deploy_record(self.d, "dev", "r1", "deploy", "done", now=300)      # a late finish of the older one
        self.assertFalse(self.rel("dev", "r2").get("closed"))
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", progress="1/3", now=310)
        self.assertFalse(self.rel("dev", "r2").get("closed"))
        self.assertEqual(self.rel("dev", "r1").get("out_at"), 100)

    def test_n_m2_legacy_record_keeps_its_own_out_time(self):
        team.deploy_record(self.d, "dev", "old", "deploy", "done", now=100)
        team.deploy_record(self.d, "dev", "new", "deploy", "run", now=200)
        data = team.deploys_of(self.d)
        for x in data["releases"]:
            if x["id"] == "old":
                x.pop("out_at", None)
        team._deploy_write(os.path.join(team.team_dir(self.d), "deploys.json"), data)
        team.deploy_record(self.d, "dev", "old", "verify", "done", now=300)
        self.assertFalse(self.rel("dev", "new").get("closed"))

    def test_n_m4_lane_without_deploy_or_verify_is_watched_in_its_last_stage(self):
        team.deploy_record(self.d, "release", "v1", "tap", "run", stages="commit,push,tap,website", now=100)
        self.assertEqual([(r["id"], c) for r, c in team.watched_records(self.d)], [("v1", "tap")])

    def test_n_l1_same_second_writes_the_later_stage_wins(self):
        team.deploy_record(self.d, "dev", "r1", "merge", "done", now=100)
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", now=100)
        self.assertEqual([(r["id"], c) for r, c in team.watched_records(self.d)], [("r1", "deploy")])


class NL3(Base):
    def test_slower_k2_call_closes_its_own_card(self):
        team.deploy_record(self.d, "dev", "j1", "verify", "done", commit=self.c0, now=100)
        c1 = self.commit("one")
        c2 = self.commit("two")
        real = team.deploy_record

        def faster(*a, **k):
            r = real(*a, **k)
            path = os.path.join(team.team_dir(self.d), "deploys.json")
            data = team.deploys_of(self.d)
            data.setdefault("seen", {})["dev"] = c2         # another call got to the newer head meanwhile
            team._deploy_write(path, data)
            return r
        team.deploy_record = faster
        try:
            git(self.d, "reset", "-q", "--hard", c1)
            team.deploy_follow_base(self.d)
        finally:
            team.deploy_record = real
        mine = [r for r in team.deploys_of(self.d)["releases"] if r["id"] == c1[:7]]
        self.assertTrue(mine and mine[0].get("closed"))


class RFix(Base):
    def test_r5_a_closed_record_filled_later_does_not_close_the_live_one(self):
        team.deploy_record(self.d, "dev", "r1", "merge", "done", now=100)
        team.deploy_record(self.d, "dev", "r2", "deploy", "run", now=200)       # J1 closes r1
        team.deploy_record(self.d, "dev", "r1", "verify", "done", now=300)      # its deploy is filled later
        r = {x["id"]: x for x in team.deploys_of(self.d)["releases"]}
        self.assertTrue(r["r1"].get("closed"))
        self.assertFalse(r["r2"].get("closed"))

    def test_r7_lane_without_deploy_keeps_a_release_that_is_going_out(self):
        self.conf('[queue]\nlane = "rel"\n')
        team.deploy_record(self.d, "rel", "j0", "release", "done", stages="commit,merge,release", commit=self.c0, now=100)
        h1 = self.commit("one")
        team.deploy_follow_base(self.d)
        team.deploy_record(self.d, "rel", h1[:7], "release", "run", now=200)
        self.commit("two")
        team.deploy_follow_base(self.d)
        r = {x["id"]: x for x in team.deploys_of(self.d)["releases"]}
        self.assertFalse(r[h1[:7]].get("closed"))

    def test_r8_sh_timeout_is_not_held_by_a_grandchild_that_keeps_the_pipe(self):
        import time
        t = time.time()
        code, _ = team._sh("python3 -c \"import subprocess,time;subprocess.Popen(['sleep','6'],start_new_session=True);time.sleep(30)\"", self.d, 1)
        self.assertEqual(code, 124)
        self.assertLess(time.time() - t, 4)

    def test_r8e_command_that_exits_but_leaves_a_child_on_the_pipe_returns_its_exit_and_output(self):
        import time
        t = time.time()
        code, out = team._sh("python3 -c \"import subprocess;subprocess.Popen(['sleep','8'],start_new_session=True)\"; echo hi; exit 3", self.d, 30, tick=lambda: None)
        self.assertEqual((code, out.strip()), (3, "hi"))
        self.assertLess(time.time() - t, 6)


for _c in (NReview, NL3, RFix):
    for n in list(vars(Base)):
        if n.startswith("test_") and n not in vars(_c):
            setattr(_c, n, None)


if __name__ == "__main__":
    unittest.main()
