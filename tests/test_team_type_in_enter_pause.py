import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
path = os.path.join(BIN, "hivemux-team")
loader = importlib.machinery.SourceFileLoader("hivemux_team_typein", path)
spec = importlib.util.spec_from_loader("hivemux_team_typein", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)


def run_type_in(text, still_there):
    events = []
    g = team.type_in.__globals__

    def fake_tmux(*a):
        events.append(("tmux",) + a)
        return "%1 claude" if "#{pane_id} #{pane_current_command}" in a else ""

    def fake_sleep(s):
        events.append(("sleep", s))

    fake_run = mock.Mock(return_value=subprocess.CompletedProcess([], 1, "", ""))
    with mock.patch.dict(g, {"tmux": fake_tmux}), \
         mock.patch.dict(g, {"prompt_free": lambda pane: not still_there}), \
         mock.patch("subprocess.run", fake_run), \
         mock.patch("time.sleep", fake_sleep):
        team.type_in("%1", text)
    return events


def enters(events):
    return [i for i, e in enumerate(events) if e[0] == "tmux" and e[-1] == "Enter"]


class TypeInEnterTest(unittest.TestCase):
    def test_enter_after_a_pause(self):
        events = run_type_in("x" * 3000, still_there=False)
        typed = [i for i, e in enumerate(events) if e[0] == "tmux" and "-l" in e]
        ent = enters(events)
        self.assertTrue(typed and ent)
        between = [e[1] for e in events[typed[0] + 1:ent[0]] if e[0] == "sleep"]
        self.assertTrue(between and sum(between) >= 0.4, events)

    def test_enter_again_when_text_is_still_there(self):
        events = run_type_in("x" * 3000, still_there=True)
        self.assertEqual(len(enters(events)), 2, events)

    def test_no_second_enter_when_sent(self):
        events = run_type_in("x" * 3000, still_there=False)
        self.assertEqual(len(enters(events)), 1, events)


if __name__ == "__main__":
    unittest.main()
