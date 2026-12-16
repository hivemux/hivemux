import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_ho", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_ho", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)


class HandoffsShown(unittest.TestCase):
    def test_role_message_reaches_sidebar_office_and_team_page(self):
        """A role messaging a teammate is logged, set for the sidebar line and the office letter, and listed by the team page."""
        os.environ["HIVEMUX_LANG"] = "en"
        team._LANG[0] = 0
        with tempfile.TemporaryDirectory() as folder:
            tdir = team.team_dir(folder)
            os.makedirs(tdir)
            with open(os.path.join(tdir, "team.toml"), "w") as f:
                f.write('[[role]]\nid = "planner"\nname = "기획"\nname_en = "Planner"\n\n'
                        '[[role]]\nid = "coder"\nname = "개발"\nname_en = "Coder"\n')
            tm = team.load(tdir)
            roles = {r["id"]: r for r in tm["role"]}
            sets = []
            saved = (team.role_of, team.panes, team.tmux)
            team.role_of = lambda pane: ("proj", folder, tm, roles["planner"])
            team.panes = lambda session: [{"pane": "%1", "role": "planner"}, {"pane": "%2", "role": "coder"}]

            def fake_tmux(*a):
                if a[0] == "set":
                    sets.append(a)
                return ""
            team.tmux = fake_tmux
            try:
                before = int(time.time())
                team.handoff("%1", "proj-coder", "please   build\nthe thing")
                shown = team.handoffs(folder, tm)
            finally:
                team.role_of, team.panes, team.tmux = saved

            # the sidebar line: "<epoch>\t<from>\t<to>\t<text>"
            side = next(a[-1] for a in sets if "@hivemux-handoff" in a).split("\t", 3)
            self.assertEqual(side[1:], ["Planner", "Coder", "please build the thing"])
            self.assertGreaterEqual(int(side[0]), before)
            # the office letter flies from the planner's pane to the coder's
            letter = next(a[-1] for a in sets if "@hivemux-letters" in a).split("\t")
            self.assertEqual(letter[1:], ["%1", "%2", "Planner", "Coder", "please build the thing"])
            # the team page's list
            self.assertEqual(len(shown), 1)
            h = shown[0]
            self.assertEqual((h["from"], h["to"], h["fromName"], h["toName"], h["text"]),
                             ("planner", "coder", "Planner", "Coder", "please build the thing"))


if __name__ == "__main__":
    unittest.main()
