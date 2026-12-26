import tests  # noqa: F401  guard
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import hivemux_ident as hi  # noqa: E402

# 10 = team A pane shell, 11 = its claude TUI; 30 = team B pane shell, 31 = its claude
# 20 = daemon spawned by 11, 21 = bg-spare (the conversation), 22 = the tool process
TABLE = {10: (1, "zsh"), 11: (10, "claude -n a-lead"), 30: (1, "zsh"), 31: (30, "claude -n b-lead"),
         20: (1, 'claude daemon run --origin transient --spawned-by {"label":"claude","pid":11}'),
         21: (20, "claude bg-spare"), 22: (21, "bash")}


class DaemonPane(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.old = os.environ.get("HOME")
        os.environ["HOME"] = self.home
        os.environ.pop("CLAUDE_CONFIG_DIR", None)
        self.addCleanup(lambda: os.environ.__setitem__("HOME", self.old))
        d = os.path.join(self.home, ".claude", "projects", "-p")
        os.makedirs(d)
        for sid, extra in (("old", {"type": "continued-in", "continuedInSessionId": "new"}), ("new", None)):
            with open(os.path.join(d, sid + ".jsonl"), "w") as f:
                f.write(json.dumps({"type": "user"}) + "\n")
                if extra:
                    f.write(json.dumps(extra) + "\n")

    def test_finds_the_pane_of_the_spawner_without_tmux_pane(self):
        panes = [("%1", 10, "old"), ("%2", 30, "other")]
        self.assertEqual(hi.pane_of_daemon_job("new", 22, TABLE, panes), "%1")     # pane still holds the old id
        self.assertEqual(hi.pane_of_daemon_job("", 22, TABLE, panes), "")     # no id: never a guess

    def test_other_team_with_the_same_chain_is_never_taken(self):
        panes = [("%2", 30, "old")]    # holds the chain but did not spawn the daemon
        self.assertEqual(hi.pane_of_daemon_job("new", 22, TABLE, panes), "")

    def test_a_pane_of_another_conversation_is_not_taken(self):
        self.assertEqual(hi.pane_of_daemon_job("new", 22, TABLE, [("%1", 10, "zzz")]), "")
        self.assertEqual(hi.pane_of_daemon_job("new", 22, TABLE, [("%1", 10, "")]), "")

    def test_several_matches_fail_loud(self):
        table = dict(TABLE)
        table[12] = (11, "zsh")      # nested pane shell: both 10 and 12 are ancestors of the spawner chain
        table[20] = (1, 'claude daemon run --spawned-by {"pid":12}')
        self.assertEqual(hi.pane_of_daemon_job("new", 22, table, [("%1", 10, "old"), ("%3", 12, "old")]), "")

    def test_job_of_pane_x_with_daemon_spawned_by_pane_y_is_not_y(self):
        # one daemon, spawned by pane Y's Claude (11), serves a job of pane X (conversation "mine"): Y holds "old"
        panes = [("%Y", 10, "old"), ("%X", 30, "mine")]
        self.assertEqual(hi.pane_of_daemon_job("mine", 22, TABLE, panes), "")

    def test_my_pane_fallback_needs_its_own_id_and_the_pane_holding_it(self):
        env = {k: os.environ.pop(k, None) for k in ("TMUX", "TMUX_PANE", "CLAUDE_CODE_SESSION_ID")}
        self.addCleanup(lambda: [os.environ.__setitem__(k, v) for k, v in env.items() if v is not None])
        calls = []
        orig = hi.pane_of_daemon_job
        hi.pane_of_daemon_job = lambda sid, *a, **k: calls.append(sid) or ("%1" if sid == "new" else "")
        self.addCleanup(lambda: setattr(hi, "pane_of_daemon_job", orig))
        self.assertEqual(hi.my_pane(), "")                 # no id: nothing
        os.environ["CLAUDE_CODE_SESSION_ID"] = "new"
        self.assertEqual(hi.my_pane(), "%1")
        self.assertEqual(calls, ["", "new"])
        self.assertEqual(hi.my_pane(lambda *x: ""), "")     # a runner alone keeps the old answer
        self.assertEqual(hi.my_pane(lambda *x: "", daemon=True), "%1")   # hivemux-team passes both
        src = open(os.path.join(os.path.dirname(__file__), "..", "bin", "hivemux-team")).read()
        self.assertIn("hivemux_ident.my_pane(tmux, daemon=True)", src)

    def test_resume_id_of_the_job_is_kept(self):
        panes = [("%1", 10, "old")]      # job id unrelated to the chain, but it was resumed from "old"
        self.assertEqual(hi.pane_of_daemon_job("zzz", 22, TABLE, panes), "")
        self.assertEqual(hi.pane_of_daemon_job("zzz", 22, TABLE, panes, also="new"), "%1")

    def test_no_daemon_above_is_nothing(self):
        self.assertEqual(hi.pane_of_daemon_job("new", 11, TABLE, [("%1", 10, "old")]), "")


if __name__ == "__main__":
    unittest.main()
