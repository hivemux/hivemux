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
        self.assertIn("Dev", team.open_same_question(text, "should the deploy lane require the SMOKE test before every ship"))
        self.assertEqual(team.open_same_question(text, "Should the deploy lane require smoke test before every ship"), "")      # a word fewer is not a repeat
        self.assertIn("Dev", team.open_same_question(text, "Should the deploy lane require smoke test before every ship", near=True))
        rel = "## Dev · 10:00 (waiting for an answer)\n\nShip release 1.2 today?\n\n<!--hx id=rl-->\n"
        self.assertEqual(team.open_same_question(rel, "Ship release 12 today?"), "")        # punctuation is not nothing
        self.assertIn("Dev", team.open_same_question(rel, "ship release 1.2 today"))
        pr = "## Dev · 10:00 (waiting for an answer)\n\nMerge PR 412 into main now?\n\n<!--hx id=pr-->\n"
        for other in ("Merge PR 413 into main now?", "Merge PR 412 into prod now?"):
            self.assertEqual(team.open_same_question(pr, other), "")
        self.assertEqual(team.open_same_question("## Dev · 1 (waiting for an answer)\n\nUse cache A for the key?\n", "Use cache B for the key?", near=True), "")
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
        self.assertNotIn("tries", r)
        team.deploy_record(self.d, "dev", "r1", "deploy", "fail", now=140)
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", progress="1/4", now=150)      # a progress write starts the try too
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", progress="2/4", now=160)      # and a second one on the same try is not a new try
        st = {x["id"]: x for x in team.deploys_of(self.d)["releases"]}["r1"]["stages"]["deploy"]
        self.assertEqual((st["try"], st["failed"]), (3, 2))
        team.deploy_record(self.d, "dev", "r9", "verify", "run", now=200)
        team.deploy_record(self.d, "dev", "r10", "verify", "run", now=210)
        team.deploy_close_in(self.d, "dev", "r9", "retried:r10", new="r10")
        rels = {x["id"]: x for x in team.deploys_of(self.d)["releases"]}
        self.assertEqual(rels["r9"]["reason"], "retried:r10")
        self.assertEqual((rels["r9"]["retried_by"], rels["r10"]["retry_of"]), ("r10", "r9"))
        self.assertIsNone(team.deploy_find(self.d, "dev", "nope"))
        team.deploy_record(self.d, "dev", "r3", "deploy", "run", now=300)       # a first run has no attempts
        self.assertNotIn("try", {x["id"]: x for x in team.deploys_of(self.d)["releases"]}["r3"]["stages"]["deploy"])


class Cli(Step5):
    """deploy_cmd --retry-of through the command, the kept failure files and the page line"""
    def test_retry_of_refuses_itself_and_an_unknown_id_before_writing_and_links_both_ways(self):
        keep = team.project
        team.project = lambda session: ("s", self.d)
        self.addCleanup(setattr, team, "project", keep)
        team.deploy_record(self.d, "dev", "r1", "deploy", "fail", now=100)
        for args in (["dev", "r2", "deploy", "--retry-of", "r2"], ["dev", "r2", "deploy", "--retry-of", "ghost"]):
            with self.assertRaises(SystemExit):
                team.deploy_cmd("s", args)
        self.assertEqual([x["id"] for x in team.deploys_of(self.d)["releases"]], ["r1"])        # nothing written
        team.deploy_cmd("s", ["dev", "r2", "deploy", "run", "--retry-of", "r1"])
        rels = {x["id"]: x for x in team.deploys_of(self.d)["releases"]}
        self.assertEqual((rels["r1"]["retried_by"], rels["r2"]["retry_of"], rels["r1"]["reason"]), ("r2", "r1", "retried:r2"))

    def test_f_failure_files_are_numbered_after_the_highest_even_when_old_ones_are_gone(self):
        self.watch("echo boom-$RANDOM; exit 1")
        w = self.once()
        res = team.watch_result(self.d, w)
        base = os.path.dirname(res)
        first = sorted(x for x in os.listdir(base) if ".fail." in x)
        self.assertTrue(first)
        for n in (7, 8):
            open(os.path.join(base, "w1" + f".fail.{n}.txt"), "w").write("old")
        os.remove(os.path.join(base, first[0]))
        w = team._watch_read(self.path)
        w["due"] = 0
        team._watch_write(self.path, w)
        self.once()
        self.assertIn("w1.fail.9.txt", os.listdir(base))

    def test_the_page_says_the_try_in_words_on_the_card(self):
        html = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "share", "office", "team.html"), encoding="utf-8").read()
        self.assertIn("function dpTries", html)
        self.assertIn("${dpTries(sts, r)}", html)
        self.assertIn("번째 시도", html)


class AskRepeat(unittest.TestCase):
    """ask: the same text twice is refused, a question that differs by a number, a name or A/B is asked"""
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        os.makedirs(os.path.join(self.d, ".hivemux"))
        names = ("project", "load", "tmux", "lang", "send_msg", "panes", "prompt_free")
        saved = {n: getattr(team, n) for n in names}
        self.addCleanup(lambda: [setattr(team, n, v) for n, v in saved.items()])
        team.project = lambda s: ("p", self.d)
        team.load = lambda d, **k: {"role": [{"id": "lead", "lead": True}, {"id": "plan"}]}
        team.tmux = lambda *a: ""
        team.lang = lambda: "en"
        team.send_msg = lambda *a, **k: (1, True)

    def ask(self, q):
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e:
            try:
                team.ask_cmd(None, [q, "--role", "plan"])
            except SystemExit:
                return False
        return True

    def test_only_the_same_text_is_refused(self):
        self.assertTrue(self.ask("Merge PR 412 into main?"))
        self.assertFalse(self.ask("merge PR 412 into main"))
        for other in ("Merge PR 413 into main?", "Merge PR 412 into prod?", "Merge PR 414 into main?"):
            self.assertTrue(self.ask(other), other)
        self.assertEqual(len(team.open_questions(self.d)), 4)


class QueueWiring(unittest.TestCase):
    def test_m5_the_queue_is_told_which_watches_block_its_lane(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(d, ".hivemux"))
        open(os.path.join(d, ".hivemux", "team.toml"), "w").write('[[role]]\nid = "lead"\nlead = true\n[queue]\nbase = "main"\nlane = "dev"\n')
        os.makedirs(team.watch_dir(d), exist_ok=True)
        team._watch_write(os.path.join(team.watch_dir(d), "w1.json"), {"name": "w1", "role": "lead", "run": "true", "blocks": "dev", "on": True, "fail_since": 5, "fail_line": "boom"})
        keep = team.project
        team.project = lambda s: ("s", d)
        self.addCleanup(setattr, team, "project", keep)
        q, _, _ = team.queue_of("s")
        self.assertEqual([x[0] for x in q.blocked("dev")], ["w1"])
        self.assertEqual(q.blocked("prod"), [])


class Holds(unittest.TestCase):
    """N4: a check whose mark command failed once is run again when the mark is the same again"""
    def test_a_mark_error_does_not_make_the_next_equal_mark_skip_the_check(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(d, ".hivemux"))
        open(os.path.join(d, ".hivemux", "team.toml"), "w").write('[[role]]\nid = "lead"\nlead = true\n')
        flag = os.path.join(d, "bad")
        w = {"name": "w1", "role": "lead", "run": "true", "mark": f"test ! -e {flag} && echo m1", "until": int(time.time()) + 999, "every": 60, "at": "",
             "days": "", "cwd": d, "blocks": "dev", "on": True, "made": 1, "due": 0, "last_mark": "m1", "runs": 0, "last": None, "wake": None}
        os.makedirs(team.watch_dir(d), exist_ok=True)
        path = os.path.join(team.watch_dir(d), "w1.json")
        team._watch_write(path, w)
        open(flag, "w").close()
        team._watch_once(d, path, int(time.time()))
        self.assertTrue(team._watch_read(path).get("fail_since"))        # cannot tell: held
        os.remove(flag)
        w = team._watch_read(path)
        w["due"] = 0
        team._watch_write(path, w)
        team._watch_once(d, path, int(time.time()))
        self.assertFalse(team._watch_read(path).get("fail_since"))       # the mark came back equal, the check ran and passed


class OverrideWho(unittest.TestCase):
    """queue override: the caller's pane decides who it is; another team's pane, a --role that is not the pane's and a role the team lacks are refused"""
    def setUp(self):
        self.calls = []
        class Q:
            def override(q, check, reason, who): self.calls.append((check, reason, who))
        self.keep = {k: getattr(team, k) for k in ("queue_of", "_my_pane", "role_of", "load", "team_dir", "die")}
        team.queue_of = lambda s: (Q(), "mine", "/x")
        team.team_dir = lambda f: f
        team.load = lambda d, **k: {"role": [{"id": "lead"}, {"id": "qa"}]}
        team.die = lambda m: (_ for _ in ()).throw(SystemExit(m))
        self.found = None
        team._my_pane = lambda: "%1" if self.found else ""
        team.role_of = lambda pane: self.found
        self.addCleanup(lambda: [setattr(team, k, v) for k, v in self.keep.items()])

    def run_(self, *a):
        team.queue_cmd("mine", ["override", "smoke", "--reason", "flake", *a])

    def test_user_with_no_pane_is_user_and_a_role_pane_is_that_role(self):
        self.run_()
        self.found = ("mine", None, None, {"id": "qa"})
        self.run_()
        self.assertEqual([c[2] for c in self.calls], ["user", "qa"])

    def test_refused_cases_record_nothing(self):
        self.found = ("other", None, None, {"id": "lead"})
        with self.assertRaises(SystemExit):
            self.run_()
        self.found = ("mine", None, None, {"id": "qa"})
        with self.assertRaises(SystemExit):
            self.run_("--role", "lead")
        self.found = None
        with self.assertRaises(SystemExit):
            self.run_("--role", "ghost")
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
