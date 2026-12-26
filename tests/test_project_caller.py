"""project() without -s finds the caller's team (its pane, else the team of its folder); never the tmux client's current session."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, subprocess, sys, tempfile, unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_pc", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_pc", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)


class Caller(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ)          # these model a plain terminal, not a Claude window
        env.start()
        self.addCleanup(env.stop)
        for k in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID"):
            os.environ.pop(k, None)
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.a, self.b, self.none = (os.path.join(self.tmp, n) for n in ("a", "b", "none"))
        for d in (self.a, self.b):
            os.makedirs(os.path.join(d, ".hivemux"))
            open(os.path.join(d, ".hivemux", "team.toml"), "w").close()
        os.makedirs(self.none)
        self.saved = (team.tmux, team.folders, team.folder_of, os.getcwd(), os.environ.pop("TMUX_PANE", None))
        def fake(*a):
            if a == ("display", "-p", "#{pid}"):
                return "111\n"
            if a[:2] == ("display", "-p") and "-t" not in a:
                return "B\n"            # the client is looking at team B
            if a[:3] == ("display", "-p", "-t"):
                return {"%a": "A\n", "%b": "B\n"}.get(a[3], "")
            return ""
        team.tmux = fake
        team.folders = lambda: {"A": self.a, "B": self.b}
        team.folder_of = lambda s: {"A": self.a, "B": self.b}.get(s, "")

    def tearDown(self):
        team.tmux, team.folders, team.folder_of, cwd, pane = self.saved
        os.chdir(cwd)
        if pane:
            os.environ["TMUX_PANE"] = pane

    def test_folder_of_a_team_gives_that_team_not_the_clients_session(self):
        os.chdir(self.a)
        self.assertEqual(team.project(None), ("A", self.a))

    def test_a_pane_gives_its_own_session(self):
        os.chdir(self.none)
        os.environ.update(TMUX_PANE="%a", TMUX="/tmp/s,111,0")
        try:
            self.assertEqual(team.project(None)[0], "A")
        finally:
            del os.environ["TMUX_PANE"], os.environ["TMUX"]

    def test_a_pane_name_without_tmux_is_no_pane(self):
        os.chdir(self.none)
        os.environ["TMUX_PANE"] = "%a"
        try:
            with self.assertRaises(SystemExit):
                team.project(None)                             # TMUX unset: the pane id is not trusted
        finally:
            del os.environ["TMUX_PANE"]

    def test_a_worktree_of_a_team_gives_that_team(self):
        subprocess.run(["git", "init", "-q", self.a], check=True)
        subprocess.run(["git", "-C", self.a, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        wt = os.path.join(self.tmp, "wt")
        subprocess.run(["git", "-C", self.a, "worktree", "add", "-q", wt], check=True)
        os.chdir(wt)
        self.assertEqual(team.project(None), ("A", self.a))

    def test_a_worktree_with_tracked_team_files_gives_the_main_checkouts_team(self):
        subprocess.run(["git", "init", "-q", self.a], check=True)
        subprocess.run(["git", "-C", self.a, "add", "-f", ".hivemux/team.toml"], check=True)
        subprocess.run(["git", "-C", self.a, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "x"], check=True)
        wt = os.path.join(self.tmp, "wt2")
        subprocess.run(["git", "-C", self.a, "worktree", "add", "-q", wt], check=True)
        self.assertTrue(os.path.exists(os.path.join(wt, ".hivemux", "team.toml")))
        os.chdir(wt)
        self.assertEqual(team.project(None), ("A", self.a))

    def test_a_pane_id_from_an_earlier_tmux_server_is_no_pane(self):
        os.chdir(self.none)
        os.environ["TMUX_PANE"], os.environ["TMUX"] = "%a", "/tmp/s,111,0"
        team.tmux = lambda *a: "222\n" if a[-1] == "#{pid}" else "A\n"
        try:
            with self.assertRaises(SystemExit):
                team.project(None)
            os.environ["TMUX"] = "/tmp/s,222,0"
            self.assertEqual(team.project(None)[0], "A")
        finally:
            del os.environ["TMUX_PANE"], os.environ["TMUX"]

    def test_no_pane_and_no_team_folder_is_an_error(self):
        os.chdir(self.none)
        os.environ.update(TMUX_PANE="", TMUX="/tmp/s,111,0")
        import io, contextlib
        err = io.StringIO()
        try:
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(err), contextlib.redirect_stdout(err):
                team.project(None)
        finally:
            del os.environ["TMUX_PANE"], os.environ["TMUX"]
        self.assertRegex(err.getvalue(), "Name the project|프로젝트를 정하세요")      # this refusal, not another SystemExit

    def test_pane_and_folder_of_two_teams_is_refused_with_both_names(self):
        os.chdir(self.b)
        os.environ.update(TMUX_PANE="%a", TMUX="/tmp/s,111,0")
        try:
            with self.assertRaises(SystemExit):
                team.project(None)
        finally:
            del os.environ["TMUX_PANE"], os.environ["TMUX"]

    def test_explicit_s_to_another_team_is_allowed_and_logged(self):
        os.chdir(self.a)
        self.assertEqual(team.project("B"), ("B", self.b))
        self.assertIn("-> B", open(os.path.join(self.b, ".hivemux", "cross-team.log")).read())
        self.assertEqual(team.project("A"), ("A", self.a))
        self.assertIn("-> B", open(os.path.join(self.a, ".hivemux", "cross-team.log")).read())      # the caller's side too
        self.assertEqual(open(os.path.join(self.b, ".hivemux", "cross-team.log")).read().count("-> B"), 1)   # own team: no line


    def test_watch_from_a_pane_of_one_team_in_the_folder_of_another_writes_neither(self):
        os.chdir(self.b)
        os.environ.update(TMUX_PANE="%a", TMUX="/tmp/s,111,0")
        saved = team.role_of
        team.role_of = lambda pane: ("A", self.a, {}, {"id": "dev"})
        try:
            for args in (["add", "w", "--run", "true"], ["stop", "w"]):
                with self.assertRaises(SystemExit):
                    team.watch_cmd(None, "%a", args)
        finally:
            team.role_of = saved
            del os.environ["TMUX_PANE"], os.environ["TMUX"]
        for d in (self.a, self.b):
            self.assertFalse(os.path.exists(os.path.join(d, ".hivemux", "watches")))

    def test_ask_and_queue_submit_keep_their_role_option(self):
        got = []
        saved = team.ask_cmd, team.queue_cmd
        team.ask_cmd = lambda s, a: got.append(a)
        team.queue_cmd = lambda s, a: got.append(a)
        try:
            team.main(["ask", "q", "--role", "dev"])
            team.main(["queue", "submit", "t", "-m", "Fix: x", "--role", "dev"])
        finally:
            team.ask_cmd, team.queue_cmd = saved
        self.assertTrue(all("--role" in a for a in got) and len(got) == 2)

    def test_state_writes_to_another_team_are_refused_and_a_send_carries_the_team(self):
        os.chdir(self.a)
        for argv in (["queue", "bypass", "x"], ["reply", "--to", "m1", "ok"], ["queue", "submit", "t", "-m", "Fix: x"], ["queue", "on"],
                     ["queue", "off"], ["deploy", "close", "l", "r"], ["watch", "add", "w", "--run", "true"], ["watch", "stop", "w"],
                     ["ask", "q"], ["withdraw", "m1"], ["ref", "add", "dev", "t", "b"], ["goal", "x"], ["disband"], ["trust"],
                     ["inbox", "done", "m1"], ["move", "a", "b"], ["rename", "x"], ["pages", "default"], ["notify", "all"], ["save", "t"]):
            with self.assertRaises(SystemExit, msg=argv):
                team.main(["-s", "B"] + argv)
        for argv in (["status"], ["queue", "status"], ["watch", "list"], ["ref", "search", "x"], ["ref", "show", "1"]):
            team.refuse_foreign("B", argv[0], argv[1:])          # read-only: allowed
        team.refuse_foreign("A", "disband", []); team.refuse_foreign(None, "disband", [])   # own team, or no -s
        self.assertFalse(os.path.exists(os.path.join(self.b, ".hivemux", "queue")))
        sent = []
        saved = team.send_msg, team.role_of, team._my_pane
        team.send_msg = lambda session, to, text, frm="", kind="action", at=0: sent.append(frm) or ("1", False)
        team.role_of = lambda pane: ("A", self.a, None, {"id": "dev"})
        team._my_pane = lambda: "%a"
        try:
            import io, contextlib
            with contextlib.redirect_stdout(io.StringIO()):
                team.tell_cmd("B", ["planner", "hi"])
                team.tell_cmd("A", ["planner", "hi"])
        finally:
            team.send_msg, team.role_of, team._my_pane = saved
        self.assertEqual(sent, ["A/dev", "dev"])
        team.refuse_foreign("B", "send", ["planner", "x"])
        team.send_msg = lambda session, to, text, frm="", kind="action", at=0: sent.append(frm) or ("1", False)
        sent.clear()
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                team.tell_cmd("B", ["planner", "hi", "--from", "tool"])
        finally:
            team.send_msg = saved[0]
        self.assertEqual(sent, ["A/tool"])
        team.send_msg = lambda session, to, text, frm="", kind="action", at=0: sent.append(frm) or ("1", False)
        team.role_of = lambda pane: None                      # a plain shell in A's folder, no pane role
        sent.clear()
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                team.tell_cmd("B", ["planner", "hi"])
        finally:
            team.send_msg, team.role_of = saved[0], saved[1]
        self.assertEqual(sent, ["A/user"])
        # every command main() dispatches is refused or listed, so a new one fails here until it is classified
        import re
        src = open(os.path.join(os.path.dirname(team.__file__), "hivemux-team")).read()
        body = src[src.index("def main(argv)"):]
        cmds = set(re.findall(r'cmd (?:==|in) \(?"([a-z-]+)"', body)) | set(re.findall(r'cmd in \(([^)]*)\)', body) and
                   re.findall(r'"([a-z-]+)"', " ".join(re.findall(r'cmd in \(([^)]*)\)', body))))
        self.assertGreater(len(cmds), 30)
        for c in cmds:
            if c in team.CROSS_TEAM_OK:
                continue
            with self.assertRaises(SystemExit, msg=c):
                team.refuse_foreign("B", c, [])

    def test_my_pane_is_empty_when_the_pane_id_is_from_another_server(self):
        os.environ.update(TMUX_PANE="%a", TMUX="/tmp/s,999,0")      # live server is 111
        try:
            self.assertEqual(team._my_pane(), "")
            os.environ["TMUX"] = "/tmp/s,111,0"
            self.assertEqual(team._my_pane(), "%a")
        finally:
            del os.environ["TMUX_PANE"], os.environ["TMUX"]

    def two_on_one_folder(self, marked):
        """a plain session "0" sorting first and team session "proj", both at folder a; marked = sessions whose panes carry the team dir"""
        tdir = team.team_dir(self.a)
        def fake(*a):
            if a == ("display", "-p", "#{pid}"):
                return "111\n"
            if a[:3] == ("display", "-p", "-t"):
                return {"%p": "proj\n"}.get(a[3], "")
            if a[:2] == ("list-panes", "-a"):
                return "".join(f"{n}\t{tdir}\n" for n in marked) + "0\t\n"
            return ""
        team.tmux = fake
        team.folders = lambda: {"0": self.a, "proj": self.a}
        team.folder_of = lambda s: self.a

    def test_a_plain_session_at_the_team_folder_does_not_hide_the_team(self):
        self.two_on_one_folder(["proj"])
        os.chdir(self.a)
        self.assertEqual(team.project(None)[0], "proj")          # no pane: the one with role panes
        os.environ.update(TMUX_PANE="%p", TMUX="/tmp/s,111,0")
        try:
            self.assertEqual(team.project(None)[0], "proj")      # a role pane: no false refusal
        finally:
            del os.environ["TMUX_PANE"], os.environ["TMUX"]

    def test_two_team_sessions_or_none_on_one_folder_is_refused(self):
        os.chdir(self.a)
        for marked in (["0", "proj"], []):
            self.two_on_one_folder(marked)
            with self.assertRaises(SystemExit):
                team.project(None)

class Lint(unittest.TestCase):
    def test_no_tmux_display_or_show_without_a_target_for_identity(self):
        """display/show of #{session_name}, #{@hivemux-...} or the pane without -t asks the client, not the caller"""
        import glob, re
        # display-only uses that need no target, and the one place that asks the client on purpose: (file, text on the line) -> reason
        allowed = {("hivemux-new-claude", "display -p '#{session_name}'"): "prefix-key handler: the client's session is the one pressed in"}
        target = re.compile(r"""(?:\s|["'])-[tc]\b""")      # a real -t / -c argument, not the text "-c" inside a word
        bad = []
        for f in glob.glob(os.path.join(BIN, "hivemux*")):
            if f.endswith((".pyc", ".md")) or os.path.isdir(f):
                continue
            try:
                with open(f, encoding="utf-8") as fh:
                    lines = fh.read().splitlines()
            except (UnicodeDecodeError, OSError):
                continue
            for i, l in enumerate(lines):
                if re.search(r"""(?:tmux|\bt|TMUX_BIN\"?)\(?\"?\s*[\"',]*\s*(display|display-message|show|show-options)\b""", l) or re.search(r'tmux\("(display|show)"', l):
                    if target.search(l) or any(n == os.path.basename(f) and t in l for (n, t) in allowed):
                        continue
                    if re.search(r"session_name|@hivemux-(role|folder|teamdir)|pane_id|window_id", l):
                        bad.append(f"{os.path.basename(f)}:{i + 1}")
        self.assertEqual(bad, [])



if __name__ == "__main__":
    unittest.main()


class OnePaneReaderTest(unittest.TestCase):
    def test_only_hivemux_ident_reads_tmux_pane(self):
        """Every read of TMUX_PANE in bin/ goes through hivemux_ident.my_pane() (live server check); the shell hooks excepted"""
        import re
        bin_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
        read = re.compile(r"""environ(\.get\(|\[)\s*["']TMUX_PANE["']|getenv\(\s*["']TMUX_PANE["']""")
        bad = []
        for name in sorted(os.listdir(bin_dir)):
            path = os.path.join(bin_dir, name)
            if name == "hivemux_ident.py" or not os.path.isfile(path):
                continue
            try:
                lines = open(path, encoding="utf-8").read().splitlines()
            except (UnicodeDecodeError, OSError):
                continue
            bad += [f"{name}:{i}" for i, l in enumerate(lines, 1) if read.search(l)]
        self.assertEqual(bad, [], "read TMUX_PANE through hivemux_ident.my_pane()")
