"""bin/hivemux-denylist through bin/hivemux-hook: the team's [deny] table refuses a matching command or file with its reason; off without it."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json, os, shutil, subprocess, tempfile, unittest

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
        return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else None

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


if __name__ == "__main__":
    unittest.main()
