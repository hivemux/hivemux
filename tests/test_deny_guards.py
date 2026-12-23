"""A broken [deny] never turns the guards off (read-only, owner lock, merge gate) nor loses a deploy follow; k1a (one follow when seen twice)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import contextlib, io, json, os, shutil, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_deploy_step2 as s2
team, git = s2.team, s2.git

ROLES = '[[role]]\nid = "lead"\nlead = true\n[[role]]\nid = "rev"\nreadonly = true\n[queue]\nbase = "main"\nmerge_gate = true\n'


def follows(d):
    wd = team.watch_dir(d)
    return sorted(n for n in os.listdir(wd) if n.startswith("follow-")) if os.path.isdir(wd) else []


RL = ROLES[:ROLES.index('[queue]')]            # the roles without the queue table


class Proj(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        git(self.d, "init", "-q", "-b", "main")
        os.makedirs(os.path.join(self.d, ".hivemux"))

    def toml(self, text):
        open(os.path.join(self.d, ".hivemux", "team.toml"), "w").write(text)


class Follow(Proj):
    def ship(self, deny):
        self.toml('[[role]]\nid = "lead"\nlead = true\n[deploy.lanes.dev]\nfollow = "exit 3"\n' + deny)
        git(self.d, "commit", "-q", "--allow-empty", "-m", "start")
        team.deploy_record(self.d, "dev", "j1", "verify", "done", commit=git(self.d, "rev-parse", "HEAD"), now=100)
        team.deploy_follow_base(self.d)
        git(self.d, "commit", "-q", "--allow-empty", "-m", "Fix: two")
        team.deploy_follow_base(self.d)
        team.deploy_follow_base(self.d)
        return git(self.d, "rev-parse", "HEAD")

    def test_k1a_a_merge_starts_one_follow_even_when_seen_twice(self):
        head = self.ship("")
        self.assertEqual(len(follows(self.d)), 1)
        self.assertTrue(follows(self.d)[0].startswith("follow-dev-" + head[:7] + "-"))
        self.assertEqual({x["id"]: x for x in team.deploys_of(self.d)["releases"]}[head[:7]]["stages"]["deploy"]["state"], "run")

    def test_a_bad_deny_list_does_not_lose_the_follow(self):
        for deny in ('[deny]\n"(" = "broken"\n', '[deny]\n"x" = 5\n', '[deny]\n"\\.env" = "bad escape"\n'):
            with self.subTest(deny=deny):
                shutil.rmtree(self.d, True)
                self.setUp()
                self.ship(deny)
                self.assertEqual(len(follows(self.d)), 1)

    def test_load_without_strict_reads_the_rest_when_the_bad_escape_is_in_deny(self):
        self.toml(ROLES + '[deny]\n"\\.env" = "x"\n"danger" = "no"\n')
        with self.assertRaises(ValueError):
            team.load(os.path.join(self.d, ".hivemux"))
        t = team.load(os.path.join(self.d, ".hivemux"), strict=False)
        self.assertEqual([r["id"] for r in t["role"]], ["lead", "rev"])
        self.assertIn("team.toml", t["deny_error"])
        self.toml(ROLES + '[x]\na = "\\.b"\n')                 # a bad escape elsewhere cannot be read around
        with self.assertRaises(ValueError):
            team.load(os.path.join(self.d, ".hivemux"), strict=False)


class Guards(Proj):
    def setUp(self):
        super().setUp()
        self.run_ = []
        pane = {"@hivemux-role": "rev"}
        sess = "t-s"
        def tmux(*a):
            if a[0] == "show":
                return pane.get(a[-1], "") + "\n"
            if a[0] == "display":
                return sess + "\n" if a[-1] == "#{session_name}" else "\n"
            return ""
        saved = (team.tmux, team.folder_of)
        team.tmux, team.folder_of = tmux, lambda s: self.d
        self.addCleanup(lambda: setattr(team, "tmux", saved[0]) or setattr(team, "folder_of", saved[1]))
        self.pane = pane

    def out(self, fn, *a):
        b = io.StringIO()
        with contextlib.redirect_stdout(b):
            fn(*a)
        s = b.getvalue().strip()
        return json.loads(s)["hookSpecificOutput"] if s else None

    def test_a_bad_deny_list_leaves_read_only_owner_lock_and_merge_gate_on(self):
        for deny in ('[deny]\n"(" = "broken"\n"danger" = "no"\n', '[deny]\n"\\.env" = "bad escape"\n"danger" = "no"\n', '[deny]\n"x" = 5\n', ''):
            with self.subTest(deny=deny):
                self.toml(ROLES + deny)
                d = self.out(team.may_write, "%1", os.path.join(self.d, "src.txt"))
                self.assertEqual(d["permissionDecision"], "deny")
                self.assertEqual(self.out(team.may_write, "%1", team.notes_path(self.d, "rev"))["permissionDecision"], "allow")
                self.pane["@hivemux-role"] = "lead"
                g = self.out(team.guard, "%1", {"tool_name": "Bash", "tool_input": {"command": "gh pr merge 1"}, "cwd": self.d})
                self.assertEqual(g["permissionDecision"], "deny")
                self.pane["@hivemux-role"] = "rev"

    def test_an_unreadable_team_toml_denies_loudly_except_a_write_to_team_toml(self):
        self.toml(ROLES + '[x]\na = "\\.b"\n')
        d = self.out(team.may_write, "%1", os.path.join(self.d, "src.txt"))
        self.assertEqual(d["permissionDecision"], "deny")
        self.assertIn("team.toml", d["permissionDecisionReason"])
        own = os.path.join(self.d, ".hivemux", "team.toml")
        self.assertIsNone(self.out(team.may_write, "%1", own))          # no decision: the normal prompt, nothing skipped
        self.pane["@hivemux-role"] = "lead"
        for tool, ti, want in (("Bash", {"command": "git status"}, "deny"), ("Write", {"file_path": os.path.join(self.d, "a.py")}, "deny"),
                               ("Write", {"file_path": own}, None)):
            got = self.out(team.guard, "%1", {"tool_name": tool, "tool_input": ti, "cwd": self.d})
            self.assertEqual(got and got["permissionDecision"], want, (tool, ti))

    def test_only_the_teams_own_team_toml_is_exempt_when_unreadable(self):
        self.toml(ROLES + '[x]\na = "\\.b"\n')
        os.makedirs(os.path.join(self.d, "src"))
        other = os.path.join(tempfile.mkdtemp(), "other"); os.makedirs(os.path.join(other, ".hivemux"))
        open(os.path.join(other, ".hivemux", "team.toml"), "w").close()
        os.symlink(os.path.join(other, ".hivemux", "team.toml"), os.path.join(self.d, "src", "team.toml"))
        for p in ("src/team.toml", os.path.join(other, ".hivemux", "team.toml"), "team.toml", os.path.join(self.d, ".hivemux", "..", "..", "x", "team.toml")):
            self.assertEqual(self.out(team.may_write, "%1", p)["permissionDecision"], "deny", p)
        self.assertIsNone(self.out(team.may_write, "%1", os.path.join(self.d, ".hivemux", "..", ".hivemux", "team.toml")))

    def test_a_relative_path_is_read_from_the_hooks_cwd_and_dir_links_resolve_before_dotdot(self):
        self.toml(ROLES + '[x]\na = "\\.b"\n')
        os.makedirs(os.path.join(self.d, "sub"))
        elsewhere = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, elsewhere, True)
        os.makedirs(os.path.join(elsewhere, "deep", "deeper"))
        os.makedirs(os.path.join(elsewhere, ".hivemux"))
        open(os.path.join(elsewhere, ".hivemux", "team.toml"), "w").close()
        os.symlink(os.path.join(elsewhere, "deep", "deeper"), os.path.join(self.d, "lnk"))
        self.pane["@claude_pwd"] = elsewhere                       # the pane's note is stale; the hook's cwd is the truth
        self.assertIsNone(self.out(team.may_write, "%1", "../.hivemux/team.toml", os.path.join(self.d, "sub")))
        self.assertEqual(self.out(team.may_write, "%1", "../.hivemux/team.toml", elsewhere)["permissionDecision"], "deny")
        # lnk/../../.hivemux/team.toml: by abspath it is d/.hivemux/team.toml, by realpath it is elsewhere/.hivemux/team.toml
        self.assertEqual(self.out(team.may_write, "%1", os.path.join(self.d, "lnk", "..", "..", ".hivemux", "team.toml"))["permissionDecision"], "deny")

    def test_the_hook_hands_its_own_cwd_to_may_write(self):
        import subprocess
        hook = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "hivemux-hook")
        t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, t, True)
        os.makedirs(t + "/bin")
        for n, b in (("tmux", 'case "$*" in *hivemux-role*) echo rev;; *@claude_pwd*) echo /stale/pane/note;; esac'), ("hivemux-team", f'echo "$*" >> {t}/teamlog')):
            open(f"{t}/bin/{n}", "w").write("#!/bin/sh\n" + b + "\n")
            os.chmod(f"{t}/bin/{n}", 0o755)
        bindir = os.path.dirname(hook)
        for n in os.listdir(bindir):
            if not os.path.exists(f"{t}/bin/{n}") and n != "hivemux-hook":
                os.symlink(os.path.join(bindir, n), f"{t}/bin/{n}")
        shutil.copy(hook, t + "/bin/hivemux-hook")
        inp = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": "../x.md"}, "cwd": "/real/cwd", "session_id": "s"})
        subprocess.run([t + "/bin/hivemux-hook", "PreToolUse"], input=inp, text=True, capture_output=True,
                       env=dict(os.environ, PATH=t + "/bin:" + os.environ["PATH"], TMUX_PANE="%1", TMUX="x"))
        self.assertIn("may-write %1 ../x.md /real/cwd", open(t + "/teamlog").read())      # the pane's note says /stale/pane/note; the hook's cwd goes first

    def test_a_table_after_a_bad_deny_still_loads(self):
        self.toml(RL + '[deny]\n"\\.env" = "bad escape"\n[queue]\nmerge_gate = true\n')
        t = team.load(os.path.join(self.d, ".hivemux"), strict=False)
        self.assertTrue(t["queue"]["merge_gate"])
        self.assertTrue(t.get("deny_error"))
        for hdr in ("[ deny ]", "[deny]  # c", '["deny"]'):
            self.toml(RL + hdr + '\n"\\.env" = "bad escape"\n[queue]\nmerge_gate = true\n')
            self.assertTrue(team.load(os.path.join(self.d, ".hivemux"), strict=False)["queue"]["merge_gate"], hdr)

    def test_a_team_toml_nobody_can_read_denies(self):
        self.toml(ROLES)
        p = os.path.join(self.d, ".hivemux", "team.toml")
        os.chmod(p, 0)
        self.addCleanup(os.chmod, p, 0o600)
        if os.access(p, os.R_OK):
            self.skipTest("root reads anything")
        self.assertEqual(self.out(team.may_write, "%1", os.path.join(self.d, "src.txt"))["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
