"""--team-api --remote (docs/remote-seam.md §1, checks 8e/8f): only the enabled projects, nothing that names a folder, a Mac or
another project, a closed list of post actions, and a state that is equal on two calls of a quiet team"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, json, os, shutil, sys, tempfile, unittest
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
import hivemux_remote_seam as seam
lo = importlib.machinery.SourceFileLoader("hmoffice_remote", os.path.join(BIN, "hivemux-office"))
O = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmoffice_remote", lo)); lo.exec_module(O)


class RemoteApi(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.a, self.b = os.path.join(self.d, "alpha"), os.path.join(self.d, "beta")
        for f in (self.a, self.b):
            os.makedirs(os.path.join(f, ".hivemux"))
        with open(os.path.join(self.a, "note.md"), "w") as f:
            f.write("hi")
        self.posted = []
        state = {"lang": "en", "nav": {"x": 1},
                 "projects": [{"name": "alpha", "folder": self.a, "team": True, "marks": ["m"], "turn": 1, "ans": 0},
                              {"name": "beta", "folder": self.b, "team": True, "marks": [], "turn": 0, "ans": 2}],
                 "templates": [{"id": "web", "path": "/Users/x/share/teams/web"}],
                 "project": {"project": "alpha", "folder": self.a, "ssh": "mac2", "team": {
                     "questions": [{"body": "see the note please (free text is kept as written)", "file": os.path.join(self.a, "note.md")}],
                     "watches": [{"result": os.path.join(self.a, "out.txt"), "other": "/etc/passwd"}], "now": 5}}}
        self.state = state
        self.saved = {n: getattr(O, n) for n in ("local_team_state", "team_post", "answers", "team_call")}
        self.addCleanup(lambda: [setattr(O, n, v) for n, v in self.saved.items()])
        O.local_team_state = lambda name: json.loads(json.dumps(self.state))
        O.team_post = lambda action, req: self.posted.append((action, req)) or {"ok": True}
        O.answers = lambda *a, **k: [{"project": "alpha", "head": "h"}, {"project": "beta", "head": "secret"}]
        O.teams.folders = lambda: {"alpha": self.a, "beta": self.b}

    def call(self, *argv, only=("alpha",)):
        return O.remote_api(list(argv), list(only))

    def test_e_state_shows_only_enabled_projects_without_folder_ssh_nav(self):
        out = self.call("state", "alpha")
        t = json.dumps(out)
        self.assertEqual([p["name"] for p in out["projects"]], ["alpha"])
        for word in ('"folder"', '"ssh"', '"nav"', '"marks"', "beta", self.d, "/etc/passwd", "/Users/x"):
            self.assertNotIn(word, t)
        q = out["project"]["team"]["questions"][0]
        self.assertEqual(q["file"], "note.md")                                  # a path inside the project is relative now
        self.assertEqual(out["project"]["team"]["watches"][0]["result"], "out.txt")

    def test_e_a_home_path_is_scrubbed_like_an_absolute_one(self):
        self.state["project"]["team"]["watches"][0]["result"] = "~/secret/out.txt"
        self.state["project"]["team"]["watches"][0]["other"] = "~"
        t = json.dumps(self.call("state", "alpha"))
        self.assertNotIn("~", t)
        for word in ("~/notes", "~/y"):
            self.assertNotIn(word, seam.say_clean(f"see {word} here"))

    def test_e_a_project_not_enabled_is_not_confirmed(self):
        for kind in (("state", "beta"), ("state", "nosuch"), ("report", "beta"), ("file", "beta", "x.md"), ("prompt", "beta", "dev"), ("answers", "beta")):
            self.assertEqual(self.call(*kind), {"ok": False, "say": "No such project"}, kind)
        self.assertEqual(self.call("state", "alpha", only=()), {"ok": False, "say": "No such project"})

    def test_e_empty_only_shows_nothing(self):
        self.assertEqual(self.call("state", "", only=())["projects"], [])
        self.assertEqual(self.call("answers", "", only=()), {"items": []})

    def test_e_answers_of_all_hold_only_enabled(self):
        self.assertEqual([a["head"] for a in self.call("answers", "")["items"]], ["h"])

    def test_e_two_state_calls_are_equal(self):
        a = self.call("state", "alpha")
        self.state["project"]["team"]["now"] = 99                               # a clock-like field moved
        b = self.call("state", "alpha")
        self.assertEqual(a["rev"], b["rev"])
        self.state["project"]["team"]["questions"] = []
        self.assertNotEqual(a["rev"], self.call("state", "alpha")["rev"])      # a real change moves it

    def test_e_file_outside_the_project_is_refused(self):
        os.symlink("/etc", os.path.join(self.a, "out"))
        for path in ("../x", "out/hosts", "/etc/hosts", "../beta/.hivemux/team.toml"):
            r = self.call("file", "alpha", path)
            self.assertFalse(r["ok"], path)
            self.assertNotIn(self.d, json.dumps(r))

    def test_f_post_is_a_closed_list(self):
        for action in ("disband", "role/delete", "role", "assist", "somethingnew", "file/open"):
            r = self.call("post", action, json.dumps({"project": "alpha"}))
            self.assertFalse(r["ok"], action)
        self.assertEqual(self.posted, [])
        self.assertTrue(self.call("post", "question/done", json.dumps({"project": "alpha"}))["ok"])
        self.assertEqual(len(self.posted), 1)

    def test_f_post_to_another_project_or_another_mac_is_refused(self):
        self.assertFalse(self.call("post", "question/done", json.dumps({"project": "beta"}))["ok"])
        self.assertFalse(self.call("post", "question/done", json.dumps({"project": "alpha", "ssh": "mac2"}))["ok"])
        self.assertEqual(self.posted, [])

    def test_say_has_no_path(self):
        self.assertEqual(seam.say_clean("cannot read /Users/me/proj/x.md now"), "cannot read  now")

    def test_parse(self):
        self.assertEqual(seam.parse(["--remote", "--only", "a,b", "state", "a"]), (True, ["a", "b"], ["state", "a"]))
        self.assertEqual(seam.parse(["--remote", "state", "a"]), (True, [], ["state", "a"]))
        self.assertEqual(seam.parse(["state", "a"]), (False, None, ["state", "a"]))


if __name__ == "__main__":
    unittest.main()
