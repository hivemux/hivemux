import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, json, os, shutil, sys, tempfile, types, unittest

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_ra", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_team_ra", loader))
loader.exec_module(team)


NEW = "abcd1234-5678-4abc-8def-0123456789ab"        # claude stop takes only the 8-char short form of this


class Reattach(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home, True)
        old = os.environ.get("HOME"); os.environ["HOME"] = self.home
        os.environ.pop("CLAUDE_CONFIG_DIR", None)
        self.addCleanup(lambda: os.environ.__setitem__("HOME", old))
        d = os.path.join(self.home, ".claude", "projects", "-p"); os.makedirs(d)
        for sid, extra in (("old", {"type": "continued-in", "continuedInSessionId": NEW}), (NEW, None)):
            with open(os.path.join(d, sid + ".jsonl"), "w") as f:
                f.write(json.dumps({"type": "user"}) + "\n")
                if extra:
                    f.write(json.dumps(extra) + "\n")
        self.calls = []
        self.rows = [{"pane": "%1", "role": "lead", "sid": "old"}]
        self.mine = ""
        saved = {k: getattr(team, k) for k in ("project", "panes", "_my_pane", "tmux")}
        team.project = lambda s: ("acme", "/x")
        team.panes = lambda s: self.rows
        team._my_pane = lambda: self.mine
        team.tmux = lambda *a: self.calls.append(a) or ""
        self.addCleanup(lambda: [setattr(team, k, v) for k, v in saved.items()])
        self.popen = []
        orig = team.subprocess.Popen
        team.subprocess.Popen = lambda *a, **k: self.popen.append(a)
        self.addCleanup(lambda: setattr(team.subprocess, "Popen", orig))
        self.runs = []
        orig_run, orig_which = team.subprocess.run, team.shutil.which
        self.stuck = False                        # `claude stop` succeeds but the job stays listed
        self.live = [{"sessionId": NEW, "kind": "background"}]     # None: `claude agents --json` fails
        self.shape = list

        def fake_run(cmd, *a, **k):
            self.runs.append(cmd)
            R = types.SimpleNamespace
            if cmd[1] == "agents":
                if self.live is None:
                    return R(returncode=1, stdout="", stderr="no")
                return R(returncode=0, stdout=json.dumps(self.live if self.shape is list else {"sessions": self.live}), stderr="")
            hit = [x for x in (self.live or []) if x["sessionId"].startswith(cmd[2])]
            if len(cmd[2]) != 8 or not hit:               # the real CLI: the full id is "No session matching"
                return R(returncode=1, stdout="", stderr="No session matching")
            if not self.stuck:
                self.live = [x for x in self.live if x not in hit]
            return R(returncode=0, stdout="stopped " + cmd[2], stderr="")
        team.subprocess.run = fake_run
        team.shutil.which = lambda n: "/bin/claude"
        self.addCleanup(lambda: (setattr(team.subprocess, "run", orig_run), setattr(team.shutil, "which", orig_which)))

    def test_dry_run_names_the_steps_and_touches_nothing(self):
        steps = team.reattach("acme", "lead", dry=True)
        self.assertIn("claude stop abcd1234", steps[0])
        self.assertIn("resume " + NEW, steps[1])
        self.assertEqual((self.calls, self.popen, self.runs), ([], [], []))

    def test_stops_by_the_short_id_then_resumes_the_newest_id_in_the_roles_pane(self):
        team.reattach("acme", "lead")
        self.assertIn(("set", "-p", "-t", "%1", "@claude_session", NEW), self.calls)
        self.assertIn(("set", "-p", "-t", "%1", "@claude_restart_pending", "1"), self.calls)
        self.assertEqual(len(self.popen), 1)
        self.assertEqual([c[1:] for c in self.runs if c[1] == "stop"], [["stop", "abcd1234"]])   # the full id is rejected by claude

    def die_with_nothing_set(self):
        self.calls.clear()
        with self.assertRaises(SystemExit):
            team.reattach("acme", "lead")
        self.assertEqual(([c for c in self.calls if c[0] == "set"], self.popen), ([], []))

    def test_a_job_that_stays_listed_after_the_stop_dies(self):
        self.stuck = True
        self.die_with_nothing_set()

    def test_the_job_already_gone_resumes_without_a_stop(self):
        self.live = [{"sessionId": "other", "kind": "background"}]
        team.reattach("acme", "lead")
        self.assertEqual([c for c in self.runs if c[1] == "stop"], [])
        self.assertEqual(len(self.popen), 1)

    def test_cannot_tell_dies(self):
        for live, shape in ((None, list), ([{"sessionId": "other"}], dict)):         # agents fails / not a list
            self.live, self.shape = live, shape
            self.die_with_nothing_set()

    def test_a_running_conversation_or_an_ambiguous_short_id_is_not_stopped(self):
        self.live = [{"sessionId": NEW, "kind": "interactive"}]
        self.die_with_nothing_set()
        self.live = [{"sessionId": NEW, "kind": "background"}, {"sessionId": "abcd1234-other", "kind": "background"}]
        self.die_with_nothing_set()
        self.assertEqual([c for c in self.runs if c[1] == "stop"], [])

    def test_claude_missing_dies(self):
        team.shutil.which = lambda n: None
        self.die_with_nothing_set()

    def test_never_from_the_pane_it_acts_on(self):
        self.mine = "%1"
        with self.assertRaises(SystemExit):
            team.reattach("acme", "lead")
        self.assertEqual((self.calls, self.popen, self.runs), ([], [], []))

    def test_zero_or_two_panes_fail_loud(self):
        for rows in ([], [{"pane": "%1", "role": "lead", "sid": "old"}, {"pane": "%2", "role": "lead", "sid": "old"}]):
            self.rows = rows
            with self.assertRaises(SystemExit):
                team.reattach("acme", "lead")
        self.assertEqual(self.calls, [])

    def test_a_role_of_another_team_is_not_in_this_projects_panes(self):
        self.rows = [{"pane": "%9", "role": "qa", "sid": "old"}]      # panes() lists only this project's panes
        with self.assertRaises(SystemExit):
            team.reattach("acme", "lead")


if __name__ == "__main__":
    unittest.main()
