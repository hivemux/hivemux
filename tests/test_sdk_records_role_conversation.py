"""An SDK role's new conversation is put on its list; a failing record is logged, not swallowed silently."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)


class Team:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def record(self, pane, sid):
        if self.fail:
            raise RuntimeError("boom")
        self.calls.append((pane, sid))


class RecordTest(unittest.TestCase):
    def load(self, role, team):
        loader = importlib.machinery.SourceFileLoader("sdk_record_under_test", os.path.join(BIN, "hivemux-sdk"))
        sdk = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(sdk)
        sdk.DATA = tempfile.mkdtemp()
        sdk.tmux = lambda *a: role
        sdk.team_module = lambda: team
        return sdk

    def test_a_role_pane_records_its_conversation(self):
        team = Team()
        self.load("dev\n", team).record_role_conversation("%3", "sid-1")
        self.assertEqual(team.calls, [("%3", "sid-1")])

    def test_a_pane_without_a_role_records_nothing(self):
        team = Team()
        self.load("", team).record_role_conversation("%3", "sid-1")
        self.load("dev", team).record_role_conversation("", "sid-1")
        self.assertEqual(team.calls, [])

    def test_a_failure_is_logged_and_does_not_raise(self):
        sdk = self.load("dev", Team(fail=True))
        sdk.record_role_conversation("%3", "sid-1")
        log = open(os.path.join(sdk.DATA, "sdk", "record.log")).read()
        self.assertIn("sid-1", log)
        self.assertIn("boom", log)


if __name__ == "__main__":
    unittest.main()
