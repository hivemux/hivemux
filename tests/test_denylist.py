"""bin/hivemux-denylist through bin/hivemux-hook: the team's [deny] table refuses a matching command or file with its reason; off without it."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json, os, shlex, shutil, sys, subprocess, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
ENV = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE", "HIVEMUX_CLAUDE")}


class Deny(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        os.makedirs(os.path.join(self.d, ".hivemux", "sub"))

    def toml(self, text):
        open(os.path.join(self.d, ".hivemux", "team.toml"), "w").write(text)

    def ask(self, tool, **ti):
        r = subprocess.run([os.path.join(BIN, "hivemux-hook"), "PreToolUse"], input=json.dumps({"tool_name": tool, "tool_input": ti, "cwd": os.path.join(self.d, ".hivemux", "sub")}),
                           capture_output=True, text=True, env=ENV, timeout=30)
        self.out = json.loads(r.stdout) if r.stdout.strip() else {}      # the whole stdout is ONE JSON object: Claude Code drops several
        return self.out.get("hookSpecificOutput")

    def test_a_matching_command_is_refused_with_the_reason(self):
        self.toml('[[role]]\nid = "lead"\n[deny]\n"git push --force" = "force pushes lose work; ask the lead"\n"\\\\.env$" = "secrets stay out of edits"\n')
        out = self.ask("Bash", command="cd x && git push --force origin main")
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("force pushes lose work", out["permissionDecisionReason"])
        self.assertIn("secrets stay out", self.ask("Edit", file_path="/p/.env")["permissionDecisionReason"])
        self.assertIsNone(self.ask("Bash", command="git push origin main"))
        self.assertIsNone(self.ask("Read", file_path="/p/.env"))

    def test_no_table_a_bad_pattern_or_no_team_allows(self):
        self.toml('[[role]]\nid = "lead"\n')
        self.assertIsNone(self.ask("Bash", command="git push --force"))
        self.toml('[deny]\n"(" = "broken pattern"\n"rm -rf /" = "no"\n')
        self.assertIsNone(self.ask("Bash", command="ls"))
        self.assertIsNotNone(self.ask("Bash", command="rm -rf /"))

    def test_per_command_notebook_path_and_a_mention_in_a_message(self):
        self.toml('[[role]]\nid = "lead"\n[deny]\n"git push --force" = "no force"\n"secret\\\\.ipynb$" = "notebooks stay"\n')
        self.assertEqual(self.ask("NotebookEdit", notebook_path="/p/secret.ipynb")["permissionDecision"], "deny")
        self.assertEqual(self.ask("Bash", command='git commit -m "never git push --force"')["permissionDecision"], "deny")      # a mention is refused too, plainly
        self.assertEqual(self.ask("Bash", command="echo hi; git push --force")["permissionDecision"], "deny")
        self.toml('[[role]]\nid = "lead"\n[deny]\n"git push --force" = "no force"\n"\\\\.env( |$)" = "secrets"\n')
        for c in ('cat ".env"', "cp '.env' x", 'eval "git push --force"', "sh -c 'git push --force'"):
            self.assertEqual(self.ask("Bash", command=c)["permissionDecision"], "deny", c)
        self.assertIsNone(self.ask("Bash", command="grep 'git push' notes.txt"))
        for c in ("cat < .env", "cat <.env", "echo SECRET=1 > .env", "echo x >> .env"):         # redirects, VAR=, sudo are in the text
            self.assertEqual(self.ask("Bash", command=c)["permissionDecision"], "deny", c)

    def test_deep_nesting_and_unreadable_commands_fail_closed(self):
        self.toml('[[role]]\nid = "lead"\n[deny]\n"^git push --force" = "anchored"\n')
        deep = "git push --force"
        for _ in range(10):
            deep = "eval " + shlex.quote(deep)
        for c in (deep, "eval \"bash -c 'git push --force'\"", "eval -- 'git push --force'", "builtin command eval 'git push --force'", "command bash -c 'git push --force'", "command -p bash -c 'git push --force'", "command -- eval 'git push --force'", "builtin command sh -c 'git push --force'",
                  "echo " + "$(" * 1000 + "x" + ")" * 1000):
            self.assertEqual(self.ask("Bash", command=c)["permissionDecision"], "deny", c[:60])
        self.assertIsNone(self.ask("Bash", command="git push origin main"))
        self.toml('[[role]]\nid = "lead"\n')                                       # no table: nothing is refused
        self.assertIsNone(self.ask("Bash", command=deep))

    def test_each_text_of_a_command_matters(self):
        # anchored patterns see the wrapped command (sh -c, eval, a segment); D1 raw text, D2 whole words, D3 segments, D3b segment words
        self.toml('[[role]]\nid = "lead"\n[deny]\n"^git push --force" = "anchored"\n"^rm -rf" = "anchored rm"\n"\\\\.env( |$)" = "secrets"\n')
        for c in ("bash -c 'git push --force'", "sh -c 'rm -rf build'", "env bash -c 'git push --force'", 'eval "git push --force"',
                  "cd x && git push --force", "bash -c 'cat .env; ls'", 'eval "cat .env;ls"', 'cat ".env"; ls', "git push --force 'unterminated"):
            self.assertEqual(self.ask("Bash", command=c)["permissionDecision"], "deny", c)
        for c in ("ksh -c 'git push --force'", "bash -c -- 'git push --force'", "builtin eval 'git push --force'", "/bin/bash -c 'rm -rf x'"):
            self.assertEqual(self.ask("Bash", command=c)["permissionDecision"], "deny", c)
        self.assertIsNone(self.ask("Bash", command="git push origin main"))
        deep = "eval " * 1000 + "cat .env"           # nesting is capped, never a crash that allows
        self.assertEqual(self.ask("Bash", command=deep)["permissionDecision"], "deny")
        self.toml('[[role]]\nid = "lead"\n[deny]\n"git add \\\\. && git push" = "across &&"\n')
        self.assertEqual(self.ask("Bash", command="git add '.' && git push")["permissionDecision"], "deny")

    def test_a_deny_that_is_not_a_table_is_told_in_the_hook(self):
        self.toml('deny = "danger"\n[[role]]\nid = "lead"\n')
        self.ask("Bash", command="ls")
        self.assertIn("table", self.out["systemMessage"])

    def test_a_bad_entry_before_a_match_is_one_json_with_the_deny(self):
        self.toml('[[role]]\nid = "lead"\n[deny]\n"(" = "broken"\n"danger" = "no"\n')
        out = self.ask("Bash", command="danger")
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("not a regex", out["permissionDecisionReason"])
        self.assertEqual(list(self.out), ["hookSpecificOutput"])
        self.assertIsNone(self.ask("Bash", command="ls"))
        self.assertIn("not applied", self.out["systemMessage"])          # nothing matched: one notice object
        self.toml('[[role]]\nid = "lead"\n[deny]\n"danger" = 5\n')
        self.ask("Bash", command="ls")
        self.assertIn("reason", self.out["systemMessage"])               # a non-string reason is told too

    def test_a_bad_pattern_or_a_missing_reason_fails_in_load_with_its_line(self):
        sys.path.insert(0, BIN)
        import importlib.machinery, importlib.util
        loader = importlib.machinery.SourceFileLoader("hmteam_dn", os.path.join(BIN, "hivemux-team"))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(mod)
        for bad in ('[deny]\n"(" = "broken"\n', '[deny]\n"x" = ""\n'):
            self.toml(bad)
            with self.assertRaises(ValueError):
                mod.load(os.path.join(self.d, ".hivemux"))
            self.assertIn("team.toml line", mod.load(os.path.join(self.d, ".hivemux"), strict=False)["deny_error"])      # the guards still load
        self.toml('[deny]\n"a" = "b\\q"\n')
        with self.assertRaises(ValueError) as cm:
            mod.load(os.path.join(self.d, ".hivemux"))
        self.assertTrue(str(cm.exception).startswith(os.path.join(self.d, ".hivemux", "team.toml")), str(cm.exception))      # file first, on any python

    def test_a_linked_worktree_uses_its_main_checkouts_team(self):
        env = dict(ENV, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        main = os.path.join(self.d, "main")
        os.makedirs(os.path.join(main, ".hivemux"))
        open(os.path.join(main, ".hivemux", "team.toml"), "w").write('[[role]]\nid = "lead"\n[deny]\n"danger" = "no"\n')
        for c in (["init", "-q", "-b", "main"], ["add", "-f", "."], ["commit", "-qm", "x"], ["worktree", "add", "-q", os.path.join(self.d, "wt"), "-b", "w"]):
            subprocess.run(["git", "-C", main, *c], env=env, capture_output=True)
        wt = os.path.join(self.d, "wt")
        r = subprocess.run([os.path.join(BIN, "hivemux-hook"), "PreToolUse"], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "danger"}, "cwd": wt}),
                           capture_output=True, text=True, env=ENV, timeout=30)
        self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_a_broken_list_says_so_in_one_line_with_the_place(self):
        self.toml('[[role]]\nid = "lead"\n[deny]\n"(" = "broken"\n')
        r = subprocess.run([os.path.join(BIN, "hivemux-hook"), "PreToolUse"], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": os.path.join(self.d, ".hivemux", "sub")}),
                           capture_output=True, text=True, env=ENV, timeout=30)
        msg = json.loads(r.stdout.strip().splitlines()[0])["systemMessage"]
        self.assertIn("line 4", msg)
        self.assertIn("not a regex", msg)

    def test_another_teams_list_is_not_used(self):
        other = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, other, True)
        os.makedirs(os.path.join(other, ".hivemux"))
        open(os.path.join(other, ".hivemux", "team.toml"), "w").write('[[role]]\nid = "x"\n[deny]\n"danger" = "other team"\n')
        self.toml('[[role]]\nid = "lead"\n')
        self.assertIsNone(self.ask("Bash", command="cd %s && danger" % other))


if __name__ == "__main__":
    unittest.main()
