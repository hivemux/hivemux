"""A team role's native SendMessage to a teammate goes through the inbox (a file) and is denied natively;
anyone else's message is left alone."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_native", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(team)

ROLES = [{"id": "lead", "lead": True}, {"id": "qa"}, {"id": "core"}]


class RouteTest(unittest.TestCase):
    def go(self, to, message="line one\nline two", role="core"):
        self.d = getattr(self, "d", None) or tempfile.mkdtemp()
        tm = {"role": ROLES}
        found = ("hivemux", self.d, tm, next(r for r in ROLES if r["id"] == role))
        out = io.StringIO()
        with mock.patch.object(team, "project", return_value=("hivemux", self.d)), mock.patch.object(team, "load", return_value=tm), \
             mock.patch.object(team, "team_dir", return_value=self.d), mock.patch.object(team, "panes", return_value=[]), \
             mock.patch.object(team, "role_of", return_value=found), mock.patch.object(team, "inbox_kick"), \
             mock.patch.object(team, "handoff") as ho, mock.patch.dict(os.environ, {"XDG_DATA_HOME": self.d}), \
             mock.patch("hivemux_native.LOG", os.path.join(self.d, "native.log")), contextlib.redirect_stdout(out):
            team.route_native("%1", {"tool_input": {"to": to, "message": message, "summary": "s"}})
            ib = team.inbox_of(None)[0]
            return out.getvalue(), ho, ib

    def test_message_to_a_teammate_lands_in_the_inbox_and_the_native_send_is_denied(self):
        out, ho, ib = self.go("hivemux-qa")
        d = json.loads(out)["hookSpecificOutput"]
        self.assertEqual((d["hookEventName"], d["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertEqual([m["body"] for m in ib.waiting("qa")], ["line one\nline two"])
        self.assertTrue(os.path.isdir(os.path.join(self.d, "inbox", "qa")) or ib.ids("qa"))
        ho.assert_called_once()
        with open(os.path.join(self.d, "native.log")) as f:
            self.assertRegex(f.read(), r"routed\tm\w+\thivemux-qa\ts\n")

    def test_others_go_the_native_way(self):
        for to in ("wooriga-community-planner", "user", "*", "hivemux-core"):
            out, ho, ib = self.go(to)
            self.assertEqual(out, "", to)
        self.assertEqual(ib.waiting("qa"), [])
        out, ho, ib = self.go("hivemux-qa", message={"type": "shutdown_request"})
        self.assertEqual(out, "")
        self.assertFalse(os.path.exists(os.path.join(self.d, "native.log")))


if __name__ == "__main__":
    unittest.main()
