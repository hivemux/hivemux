"""--team-api --remote (docs/remote-seam.md §1, checks 8e/8f): only the enabled projects, nothing that names a folder, a Mac or
another project, a closed list of post actions, and a state that is equal on two calls of a quiet team"""
import json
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

    def test_n31_a_second_name_in_a_switched_off_folder_stays_closed(self):
        O.teams.folders = lambda: {"alpha": self.a, "gamma": self.a, "beta": self.b}      # gamma's pane sits in alpha's folder
        for argv in (("state", "gamma"), ("report", "gamma"), ("answers", "gamma"), ("prompt", "gamma", "dev")):
            self.assertEqual(self.call(*argv, only=("gamma",)), {"ok": False, "say": "No such project"}, argv)
        self.assertEqual(self.call("turns", only=("gamma",)), {})
        self.assertEqual(self.call("post", "answer", json.dumps({"project": "gamma", "via": "remote"}), only=("gamma",)), {"ok": False, "say": "No such project"})
        self.assertEqual(self.posted, [])
        self.assertEqual(self.call("state", "gamma", only=("gamma", "alpha"))["project"]["project"], "alpha")      # both on: folder is on
        self.assertEqual(self.call("state", "beta", only=("beta",))["project"]["project"], "alpha")

    def test_e_a_project_not_enabled_is_not_confirmed(self):
        for kind in (("state", "beta"), ("state", "nosuch"), ("report", "beta"), ("file", "beta", "x.md"), ("prompt", "beta", "dev"), ("answers", "beta")):
            self.assertEqual(self.call(*kind), {"ok": False, "say": "No such project"}, kind)
        self.assertEqual(self.call("state", "alpha", only=()), {"ok": False, "say": "No such project"})

    def test_g3_page_gives_the_served_bytes_and_their_hash(self):
        import base64, hashlib
        for argv, only in ((("page",), ("alpha",)), (("page",), ())):
            r = self.call(*argv, only=only)
            data = base64.b64decode(r["b64"])
            self.assertEqual(data, O.self_contained_page())
            self.assertEqual(r["sha256"], hashlib.sha256(data).hexdigest())
        self.assertTrue(O.team_api(["page"])["ok"])

    def test_page_is_one_file_for_a_sandbox_without_network(self):
        import re
        html = O.self_contained_page().decode()
        self.assertEqual(re.findall(r'<(?:script|link|img)[^>]*(?:src|href)="/[^"]*"', html), [])      # nothing is loaded by URL
        self.assertNotIn("/ext/list", html)      # ext.js is left out
        self.assertIn("window.HM_LANG=", html)
        self.assertIn("function hmNet", html)
        # a fetch( outside hmNet is behind a shell-mode guard (project.js, i18n.js) or is hmNet's own non-shell branch
        for m in re.finditer(r"fetch\(", html):
            before = html[max(0, m.start() - 900):m.start()]
            self.assertTrue("if (SHELL) return" in before or "window.HM_LANG" in before or "if (!HM_SHELL)" in before, html[m.start() - 60:m.start() + 40])

    def test_turns_counts_only_enabled_projects_from_files_without_tmux(self):
        saved = O.teams.open_questions, O.teams.open_replies
        self.addCleanup(lambda: [setattr(O.teams, n, v) for n, v in zip(("open_questions", "open_replies"), saved)])
        O.teams.open_questions = lambda f: [1, 2] if f == self.a else [1]
        O.teams.open_replies = lambda f: [1] if f == self.a else []
        self.assertEqual(self.call("turns"), {"alpha": {"turn": 2, "ans": 1}})
        self.assertEqual(self.call("turns", only=()), {})
        self.assertEqual(self.call("turns", only=("beta", "ghost")), {"beta": {"turn": 1, "ans": 0}})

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


    def test_g1_post_needs_a_listed_project_and_says_the_same_for_every_other_case(self):
        same = {"ok": False, "say": "No such project"}
        for req in ({}, {"project": ""}, {"project": "nosuch"}, {"project": "beta"}, {"text": "x"}):
            for action in ("lead/message", "question/done"):
                self.assertEqual(self.call("post", action, json.dumps(req)), same, (action, req))
        self.assertEqual(self.posted, [])

    def test_a_question_link_outside_the_project_keeps_its_label_with_a_pc_only_marker(self):
        self.state["project"]["team"]["questions"][0]["body"] = f"see [note]({self.a}/note.md), [x](/etc/passwd), [y](https://e.com/p) and [z](~/k)"
        body = self.call("state", "alpha")["project"]["team"]["questions"][0]["body"]
        self.assertEqual(body, "see [note](note.md), [x](pc-only:), [y](https://e.com/p) and [z](pc-only:)")

    def test_every_path_in_a_question_body_is_project_relative_or_pc_only(self):
        self.state["project"]["team"]["questions"][0]["body"] = (
            f"open {self.a}/note.md or `{self.a}/sub/b.html`, not /etc/x.txt; [c]({self.a}/c.png) [o](/etc/passwd)")
        body = self.call("state", "alpha")["project"]["team"]["questions"][0]["body"]
        self.assertEqual(body, "open note.md or `sub/b.html`, not [x.txt](pc-only:); [c](c.png) [o](pc-only:)")
        self.assertNotIn(self.a, body)

    def test_file_and_image_scheme_paths_are_scrubbed_like_bare_ones(self):
        # file:///p and image:/p came through unchanged (the scrub skips a path right after ":" or "/"); the other project's folder is outside this one
        t = self.state["project"]["team"]
        t["questions"][0]["body"] = (f"a file://{self.a}/note.md b file://{self.b}/x.txt c file:///Users/x/o/y.txt d image:/Users/x/o/secret.png "
                                     f"e [l](file:///Users/x/o/z.md) f [m](file://{self.a}/note.md) g `file://{self.b}/k.txt` h http://e.com/Users/x")
        t["watches"][0]["result"] = f"file://{self.b}/r.txt"
        out = json.dumps(self.call("state", "alpha"))
        for bad in ("file:", "image:/", "/Users/x/o", self.a, self.b):
            self.assertNotIn(bad, out)
        body = self.call("state", "alpha")["project"]["team"]["questions"][0]["body"]
        self.assertIn("a note.md b [x.txt](pc-only:) c [y.txt](pc-only:) d [secret.png](pc-only:)", body)
        self.assertIn("e [l](pc-only:) f [m](note.md) g `k.txt` h http://e.com/Users/x", body)

    def test_other_file_url_forms_are_scrubbed_too(self):
        # file://localhost/p, image:///p, image://Users/p, x:file:///p, file:/tmp/p passed a Mac path (QA 12-28)
        t = self.state["project"]["team"]
        t["questions"][0]["body"] = ("a file://localhost/Users/x/o/y.txt b image:///Users/x/o/a.png c image://Users/x/o/b.png d x:file:///Users/x/o/z "
                                     "e file:/tmp/q/x.txt f [i](file://localhost/Users/x/o/a.png) g [j](image:/Users/x/o/a.png)")
        t["watches"][0]["result"] = "image:/Users/x/o/r.png"
        out = json.dumps(self.call("state", "alpha"))
        for bad in ("/Users", "/tmp", "localhost", "file:", "image:"):
            self.assertNotIn(bad, out)
        body = self.call("state", "alpha")["project"]["team"]["questions"][0]["body"]
        self.assertIn("a [y.txt](pc-only:) b [a.png](pc-only:) c [b.png](pc-only:)", body)
        self.assertIn("e [x.txt](pc-only:) f [i](pc-only:) g [j](pc-only:)", body)

    def test_no_text_field_hands_the_phone_a_mac_path(self):
        t = self.state["project"]["team"]
        t["replies"] = [{"thread": [{"text": f"saw {self.a}/note.md and /Users/x/other/plan.md, dir ~/work/proj"}]}]
        t["past"] = [{"body": f"folder {self.a} and /Users/x/work/proj."}]
        t["roles"] = [{"notes": {"full": f"/Users/x/n.md in {self.a}/sub/ and `cat /Users/x/k.log` or /Users/x/qa/<task>-<hash>/r.md; rel work/qa/<task>-<hash>/res.md; run x >/Users/x/o.log 2>&1; moved ->/Users/x/q.md; PATH=/usr/bin:/bin", "text": "~/w/a.txt", "now": "~/w/b.txt", "next": "/Users/x/c.md"}}]
        out = json.dumps(self.call("state", "alpha"))
        for bad in ("/Users/", "~/", self.a):
            self.assertNotIn(bad, out)
        self.assertIn("saw note.md and [plan.md](pc-only:)", out)
        self.assertIn("folder . and [proj](pc-only:).", out)
        self.assertIn("`cat k.log`", out)             # inside a code span: the name only, never a literal link
        self.assertIn("[r.md](pc-only:)", out)        # a <placeholder> in the path does not cut it
        self.assertIn("PATH=/usr/bin:/bin", out)
        self.assertIn("rel work/qa/<task>-<hash>/res.md;", out)
        self.assertNotIn("/Users/x", out)                          # no space after > or -> still rewrites   # a relative path with a placeholder stays whole

    def test_a_post_without_a_project_never_falls_back_to_the_caller(self):
        called = []
        saved = O.teams.lead_message
        O.teams.lead_message = lambda *a: called.append(a) or "sent"
        self.addCleanup(setattr, O.teams, "lead_message", saved)
        O.team_post = self.saved["team_post"]            # setUp stubs it; the real one is under test
        for req in ({"text": "x"}, {"project": "", "text": "x"}, {"project": "  ", "text": "x"}):
            self.assertEqual(O.team_api(["post", "lead/message", json.dumps(req)]), {"ok": False, "say": "No such project"})
        self.assertEqual(called, [])
        for kind in ("report", "prompt", "file"):
            self.assertEqual(O.team_api([kind, "", "x"]), {"ok": False, "say": "No such project"}, kind)

    def test_the_self_contained_page_draws_without_shell_js(self):
        html = O.self_contained_page().decode()
        self.assertRegex(html, r'<html\b[^>]*\bclass="hm-shell"')       # design.css hides the body until the class is on
        self.assertEqual(O._shell_class('<html lang="en" data-x="1">'), '<html lang="en" data-x="1" class="hm-shell">')
        self.assertEqual(O._shell_class('<html class="a" lang="en">'), '<html class="hm-shell a" lang="en">')

    def test_team_api_exits_1_on_ok_false_and_keeps_the_json_on_stdout(self):
        import subprocess
        env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE")}
        for argv in (["post", "lead/message", json.dumps({"project": "", "text": "x"})], ["--remote", "--only", "nosuch", "post", "answer", json.dumps({"project": "other"})]):
            r = subprocess.run([sys.executable, os.path.join(BIN, "hivemux-office"), "--team-api", *argv], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, timeout=60)
            self.assertEqual((r.returncode, json.loads(r.stdout)["ok"]), (1, False), argv)


class PostFields(unittest.TestCase):
    """docs/remote-seam.md §3, check 8f: via / dev / rid"""
    def setUp(self):
        self.f = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.f, True)
        os.makedirs(os.path.join(self.f, ".hivemux"))
        self.runs = 0

    def run_(self):
        self.runs += 1
        return {"ok": True, "n": self.runs}

    def post(self, action="question/done", **kw):
        req = {"project": "p", **kw}
        return seam.guarded(self.f, action, req, self.run_)

    def log(self):
        with open(os.path.join(self.f, ".hivemux", "remote.log")) as fh:
            return [l.rstrip("\n").split("\t") for l in fh]

    def test_same_rid_acts_once_and_returns_the_first_result(self):
        a = self.post(rid="r1", index=2)
        b = self.post(rid="r1", index=2)
        self.assertEqual((a, b, self.runs), ({"ok": True, "n": 1}, {"ok": True, "n": 1}, 1))

    def test_g2_a_reused_rid_with_another_action_project_or_body_is_refused_not_answered(self):
        self.post(rid="r1", index=2)
        refused = {"ok": False, "say": "rid-reused"}
        self.assertEqual(self.post(rid="r1", index=3), refused)
        self.assertEqual(self.post("reply/done", rid="r1", index=2), refused)
        self.assertEqual(seam.guarded(self.f, "question/done", {"project": "q", "rid": "r1", "index": 2}, self.run_), refused)
        self.assertEqual(self.runs, 1)

    def test_a_rid_older_than_24h_is_forgotten(self):
        seam.guarded(self.f, "a", {"project": "p", "rid": "r"}, self.run_, now=1000)
        seam.guarded(self.f, "a", {"project": "p", "rid": "r"}, self.run_, now=1000 + 24 * 3600 + 1)
        self.assertEqual(self.runs, 2)

    def test_rid_store_is_capped_and_drops_the_oldest(self):
        for i in range(seam.RID_MAX + 5):
            seam.guarded(self.f, "a", {"project": "p", "rid": "r%d" % i}, self.run_, now=1000 + i)
        with open(os.path.join(self.f, ".hivemux", "remote-rid.json")) as fh:
            kept = json.load(fh)
        self.assertEqual(len(kept), seam.RID_MAX)
        self.assertNotIn("r0", kept)
        self.assertIn("r%d" % (seam.RID_MAX + 4), kept)

    def test_no_rid_acts_every_time_and_a_long_rid_is_cut(self):
        self.post(index=1); self.post(index=1)
        self.assertEqual(self.runs, 2)
        self.post(rid="x" * 100); self.post(rid="x" * 64)
        self.assertEqual(self.runs, 3)

    def test_via_writes_one_line_per_post_with_a_clean_label(self):
        self.post(via="remote", dev="<img src=x onerror=1>\tph\x1b\u202eone" + "z" * 60)
        self.post(via="elsewhere", dev="x")                      # unknown via: ignored
        rows = self.log()
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(rows[0]), 5)
        self.assertLessEqual(len(rows[0][1]), 40)
        self.assertEqual(rows[0][2:], ["question/done", "p", "1"])
        self.assertNotIn("\u202e", rows[0][1])

    def test_team_post_routes_via_and_rid_through_the_guard_and_nothing_else(self):
        calls = []
        saved = O._team_post, O.teams.folders
        O._team_post = lambda action, req: calls.append(action) or {"ok": True}
        O.teams.folders = lambda: {"p": self.f}
        try:
            O.team_post("question/done", {"project": "p", "rid": "r"}); O.team_post("question/done", {"project": "p", "rid": "r"})
            O.team_post("question/done", {"project": "p"}); O.team_post("question/done", {"project": "p"})
        finally:
            O._team_post, O.teams.folders = saved
        self.assertEqual(len(calls), 3)

    def test_a_refused_post_is_logged_too(self):
        d = {"post": 1}
        O.teams.folders = lambda: {"alpha": self.f}
        r = O.remote_api(["post", "disband", json.dumps({"project": "alpha", "via": "remote", "dev": "ph"})], ["alpha"])
        self.assertFalse(r["ok"])
        self.assertEqual(self.log()[0][2:], ["disband", "alpha", "0"])


    def test_remote_voice_is_logged_like_remote_with_a_voice_column(self):
        self.post(via="remote", dev="ph"); self.post(via="remote-voice", dev="ph"); self.post(via="voice", dev="ph")
        rows = self.log()
        self.assertEqual([len(r) for r in rows], [5, 6])               # the unknown via left no line
        self.assertEqual(rows[1][2:], ["question/done", "p", "1", "voice"])

    def test_remote_voice_keeps_the_allow_list_and_the_two_team_wall(self):
        self.a = self.f; self.b = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.b, True); os.makedirs(os.path.join(self.b, ".hivemux"))
        saved = O.teams.folders; self.addCleanup(setattr, O.teams, "folders", saved)
        O.teams.folders = lambda: {"alpha": self.a, "beta": self.b}
        r = O.remote_api(["post", "disband", json.dumps({"project": "alpha", "via": "remote-voice", "dev": "ph"})], ["alpha"])
        self.assertEqual((r["ok"], open(os.path.join(self.a, ".hivemux", "remote.log")).read().split("\t")[-1].strip()), (False, "voice"))
        r = O.remote_api(["post", "answer", json.dumps({"project": "beta", "via": "remote-voice", "dev": "ph"})], ["alpha"])
        self.assertEqual(r, {"ok": False, "say": "No such project"})
        self.assertFalse(os.path.exists(os.path.join(self.b, ".hivemux", "remote.log")))
        self.assertEqual(open(os.path.join(self.a, ".hivemux", "remote.log")).read().count("\n"), 1)

    def test_caps_lists_the_vias_this_core_logs_and_needs_no_project(self):
        self.assertEqual(O.remote_api(["caps"], []), {"ok": True, "vias": ["remote", "remote-voice"]})

    def test_an_unknown_via_with_rid_or_dev_is_refused_and_acts_nowhere(self):
        saved = O.teams.folders; self.addCleanup(setattr, O.teams, "folders", saved)
        O.teams.folders = lambda: {"alpha": self.f}
        for via in ({"via": "voice2"}, {}, {"via": ""}, {"via": None}):         # an unknown, a missing and an empty via
            for extra in ({"rid": "r1"}, {"dev": "ph"}, {"rid": "r1", "dev": "ph"}):
                r = O.remote_api(["post", "question/done", json.dumps({"project": "alpha", **via, **extra})], ["alpha"])
                self.assertEqual(r, {"ok": False, "say": "Unknown via"}, (via, extra))
        self.assertFalse(os.path.exists(os.path.join(self.f, ".hivemux", "remote.log")))
        self.assertFalse(os.path.exists(os.path.join(self.f, ".hivemux", "remote-rid.json")))


class ChatIsolation(unittest.TestCase):
    """reply/new and reply/seen on project alpha never write beta's replies.json nor message beta's roles; the office post path
    and the Remote seam path both"""
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.f = {n: os.path.join(self.d, n) for n in ("alpha", "beta")}
        for f in self.f.values():
            os.makedirs(os.path.join(f, ".hivemux"))
        T = O.teams
        names = ("project", "load", "lang", "send_msg")
        saved = {n: getattr(T, n) for n in names}
        self.addCleanup(lambda: [setattr(T, n, v) for n, v in saved.items()])
        self.sent = []
        T.project = lambda s: (s, self.f[s])
        T.load = lambda d, **k: {"role": [{"id": "lead", "lead": True}, {"id": "dev"}]}
        T.lang = lambda: "en"
        T.send_msg = lambda s, to, text, frm="", kind="action", at=0: (self.sent.append((s, to)) or (7, True))
        T.folders = lambda: dict(self.f)
        self.T = T
        T.reply_new("beta", "beta's own thread")
        self.sent.clear()
        self.beta = open(T.replies_path(self.f["beta"])).read()
        self.bid = json.loads(self.beta)["items"][0]["id"]

    def assert_beta_untouched(self):
        self.assertEqual(open(self.T.replies_path(self.f["beta"])).read(), self.beta)
        self.assertTrue(all(s == "alpha" for s, _ in self.sent), self.sent)

    def test_office_post_new_and_seen_stay_in_their_project(self):
        r = O._team_post("reply/new", {"project": "alpha", "text": "@dev hello"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.sent, [("alpha", "lead")])
        O._team_post("reply/seen", {"project": "alpha", "id": self.bid})      # beta's id through alpha: nothing
        self.assert_beta_untouched()
        self.assertEqual(len(json.loads(open(self.T.replies_path(self.f["alpha"])).read())["items"]), 1)

    def test_seam_post_for_a_project_not_enabled_writes_nothing(self):
        for act, req in (("reply/new", {"text": "x"}), ("reply/seen", {"id": self.bid})):
            got = O.remote_api(["post", act, json.dumps({"project": "beta", "via": "remote", **req})], ["alpha"])
            self.assertEqual(got, {"ok": False, "say": "No such project"}, act)
        self.assertEqual(self.sent, [])
        self.assert_beta_untouched()

    def test_seam_post_for_alpha_with_betas_id_changes_nothing_of_beta(self):
        got = O.remote_api(["post", "reply/new", json.dumps({"project": "alpha", "via": "remote", "text": "hi"})], ["alpha"])
        self.assertTrue(got.get("ok"), got)
        O.remote_api(["post", "reply/seen", json.dumps({"project": "alpha", "via": "remote", "id": self.bid})], ["alpha"])
        self.assert_beta_untouched()


if __name__ == "__main__":
    unittest.main()
