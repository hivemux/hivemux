import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_send", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(team)

PANE = {"role": "dev", "cmd": "claude", "pane": "%1"}


class SendTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for k in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID"):          # a plain terminal unless a test says otherwise
            os.environ.pop(k, None)

    def go(self, panes, typed, args=("dev", "hello", "there")):
        self.d = getattr(self, "d", None) or tempfile.mkdtemp()
        with mock.patch.object(team, "project", return_value=("s", self.d)), mock.patch.object(team, "load", return_value={"role": [{"id": "dev", "lead": True}]}), \
             mock.patch.object(team, "team_dir", return_value=self.d), mock.patch.object(team, "panes", return_value=panes), \
             mock.patch.object(team, "type_in", return_value=typed) as t, mock.patch.object(team, "inbox_kick") as kick, mock.patch.object(team, "role_of", return_value=None):
            team.tell_cmd("s", list(args))
            return t, kick

    def test_no_running_role_keeps_the_message_and_asks_for_a_retry(self):
        t, kick = self.go([{**PANE, "cmd": "zsh"}], True)
        t.assert_not_called()
        kick.assert_called_once()
        with mock.patch.object(team, "project", return_value=("s", self.d)):
            ib = team.inbox_of(None)[0]
        self.assertEqual(len(ib.waiting("dev")), 1)

    def test_busy_role_keeps_it_too(self):
        t, kick = self.go([PANE], False)
        kick.assert_called_once()

    def test_delivers_with_the_id_in_front(self):
        t, kick = self.go([PANE], True)
        text = t.call_args[0][1]
        self.assertRegex(text, r"^\[m[0-9a-f]+\] from user: hello there$")

    def test_inside_claude_with_no_pane_is_refused_never_user(self):
        for k in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID"):
            with self.subTest(k):
                os.environ[k] = "1"
                with self.assertRaises(SystemExit):
                    self.go([PANE], True)
                os.environ.pop(k)

    def test_users_own_claude_window_has_a_pane_but_no_role_so_it_is_user(self):
        os.environ["CLAUDECODE"] = "1"
        with mock.patch.object(team, "_my_pane", return_value="%9"):
            t, kick = self.go([PANE], True)
        self.assertRegex(t.call_args[0][1], r"from user: hello there$")

    def test_cross_team_send_from_a_pane_is_unchanged_inside_claude(self):
        os.environ["CLAUDECODE"] = "1"
        with mock.patch.object(team, "_my_pane", return_value="%9"), mock.patch.object(team, "_foreign_caller", return_value="acme"):
            t, kick = self.go([PANE], True)
        self.assertRegex(t.call_args[0][1], r"from acme/user: hello there$")

    def test_inside_claude_a_tool_name_or_a_found_role_still_sends(self):
        os.environ["CLAUDECODE"] = "1"
        t, kick = self.go([PANE], True, args=("dev", "x", "--from", "hivemux"))
        self.assertRegex(t.call_args[0][1], r"from hivemux: x$")

    def test_a_tool_can_say_it_is_the_sender(self):
        t, kick = self.go([PANE], True, args=("dev", "idle server", "--from", "hivemux"))
        self.assertRegex(t.call_args[0][1], r"^\[m[0-9a-f]+\] from hivemux: idle server$")

    def test_queue_message_to_no_such_role_goes_to_the_lead(self):
        self.d = tempfile.mkdtemp()
        with mock.patch.object(team, "project", return_value=("s", self.d)), mock.patch.object(team, "load", return_value={"role": [{"id": "dev", "lead": True}]}), \
             mock.patch.object(team, "team_dir", return_value=self.d), mock.patch.object(team, "panes", return_value=[]), \
             mock.patch.object(team, "inbox_kick"), mock.patch.object(team, "worktrees_root", return_value=self.d):
            q = team.queue_of("s")[0]
            q.say("nobody", "shipped abc")              # must not end the run (SystemExit)
            ib = team.inbox_of(None)[0]
            self.assertEqual([m["body"] for m in ib.waiting("dev")], ["(for nobody: no such role) shipped abc"])

    def test_from_cannot_be_the_user_or_a_role(self):
        for who in ("user", "dev"):
            with self.assertRaises(SystemExit):
                self.go([PANE], True, args=("dev", "x", "--from", who))

    def test_fyi_wakes_nobody(self):
        t, kick = self.go([PANE], True, args=("dev", "note", "--fyi"))
        t.assert_not_called()
        kick.assert_not_called()

    def test_the_prompt_hook_acks_by_id(self):
        t, kick = self.go([PANE], True)
        text = t.call_args[0][1]
        with mock.patch.object(team, "project", return_value=("s", self.d)):
            ib = team.inbox_of(None)[0]
        found = ("s", self.d, {}, {"id": "dev"})
        with mock.patch.object(team, "role_of", return_value=found), mock.patch.object(team, "was_typed", return_value=True):
            team.on_prompt("%1", text)
        self.assertEqual(ib.waiting("dev"), [])

    def test_unknown_role_is_an_error(self):
        with self.assertRaises(SystemExit):
            self.go([PANE], True, args=("nobody", "x"))


if __name__ == "__main__":
    unittest.main()
