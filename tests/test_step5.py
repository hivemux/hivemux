"""Step 5: F watch keeps failing output and tells a late first run, I ask refuses a repeat, J5 a stage run again keeps its attempts."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, shutil, sys, tempfile, time, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_s5", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(team)


class Step5(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        os.makedirs(os.path.join(self.d, ".hivemux"))
        open(os.path.join(self.d, ".hivemux", "team.toml"), "w").write('[[role]]\nid = "lead"\nlead = true\n')

    def watch(self, cmd, due=0, every=60, **kw):
        w = {"name": "w1", "role": "lead", "run": cmd, "mark": "", "until": int(time.time()) + 999, "every": every, "at": "", "days": "", "cwd": self.d,
             "blocks": "", "on": True, "made": 1, "due": due, "last_mark": None, "runs": 0, "last": None, "wake": None}
        w.update(kw)
        os.makedirs(team.watch_dir(self.d), exist_ok=True)
        self.path = os.path.join(team.watch_dir(self.d), "w1.json")
        team._watch_write(self.path, w)

    def once(self):
        w = team._watch_read(self.path)
        w["due"] = min(w["due"], 0) if w["due"] <= 0 else w["due"]
        team._watch_write(self.path, w)
        return team._watch_once(self.d, self.path, int(time.time()))

    def test_f_failing_runs_are_kept_last_five_and_the_wake_names_the_file(self):
        self.watch("echo boom-$RANDOM; exit 1")
        for _ in range(7):
            w = self.once()
            w["due"] = 0
            team._watch_write(self.path, w)
        res = team.watch_result(self.d, w)
        kept = sorted(x for x in os.listdir(os.path.dirname(res)) if ".fail." in x)
        self.assertEqual(kept, [f"w1.fail.{n}.txt" for n in (3, 4, 5, 6, 7)])
        self.assertIn("w1.fail.7.txt", w["wake"]["text"])
        self.assertIn("boom", open(os.path.join(os.path.dirname(res), kept[-1])).read())

    def test_f_a_first_run_long_after_it_was_due_is_told(self):
        self.watch("true", due=int(time.time()) - 3600, every=60)
        w = team._watch_once(self.d, self.path, int(time.time()))
        self.assertIn("first time", w["wake"]["text"])
        self.watch("true", due=int(time.time()) - 30, every=60)
        self.assertFalse(team._watch_once(self.d, self.path, int(time.time())).get("wake"))

    def test_i_a_question_that_says_the_same_is_found_a_different_one_is_not(self):
        text = "## Dev · 10:00 (waiting for an answer)\n\nShould the deploy lane require the smoke test before every ship?\n\nA. yes\nB. no\n\n<!--hx id=ab-->\n"
        self.assertIn("Dev", team.open_same_question(text, "Should the deploy lane require smoke test before every ship"))
        self.assertEqual(team.open_same_question(text, "Which color should the sidebar badge be?"), "")
        done = text.replace("waiting for an answer", "answered · Dec 19 15:39")
        self.assertEqual(team.open_same_question(done, "Should the deploy lane require the smoke test before every ship?"), "")

    def test_j5_a_stage_run_again_keeps_its_attempts_and_retry_of_closes_the_old_id(self):
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", now=100)
        team.deploy_record(self.d, "dev", "r1", "deploy", "fail", detail="boom", now=110)
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", now=120)
        team.deploy_record(self.d, "dev", "r1", "deploy", "done", now=130)
        r = {x["id"]: x for x in team.deploys_of(self.d)["releases"]}["r1"]
        self.assertEqual(r["stages"]["deploy"]["try"], 2)
        self.assertEqual(r["stages"]["deploy"]["failed"], 1)
        self.assertEqual(r["tries"]["deploy"][0]["detail"], "boom")
        team.deploy_record(self.d, "dev", "r9", "verify", "run", now=200)
        team.deploy_close_in(self.d, "dev", "r9", "retried:r10")
        self.assertEqual({x["id"]: x for x in team.deploys_of(self.d)["releases"]}["r9"]["reason"], "retried:r10")
        team.deploy_record(self.d, "dev", "r3", "deploy", "run", now=300)       # a first run has no attempts
        self.assertNotIn("try", {x["id"]: x for x in team.deploys_of(self.d)["releases"]}["r3"]["stages"]["deploy"])


if __name__ == "__main__":
    unittest.main()
