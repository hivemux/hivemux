"""Deadlines: parse, add/done/list, code drops done and long-past ones, one team's deadlines never show in another's, cross-team writes refused."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import contextlib, datetime, importlib.machinery, importlib.util, io, json, os, sys, tempfile, time, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_dl", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_dl", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)


class Deadlines(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.a, self.b = (os.path.join(self.tmp, n) for n in "ab")
        for d in (self.a, self.b):
            os.makedirs(os.path.join(d, ".hivemux"))
            open(os.path.join(d, ".hivemux", "team.toml"), "w").close()
        self.saved = team.project
        team.project = lambda s: (s, {"A": self.a, "B": self.b}[s])

    def tearDown(self):
        team.project = self.saved

    def run_cmd(self, s, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            team.deadline_cmd(s, list(args))
        return out.getvalue()

    def test_parse_forms(self):
        now = datetime.datetime(2026, 12, 23, 10, 0).timestamp()
        at = lambda *a: int(datetime.datetime(*a).timestamp())
        self.assertEqual(team.deadline_parse("14:30 ship it", now), (at(2026, 12, 23, 14, 30), "ship it"))
        self.assertEqual(team.deadline_parse("08:00 early", now), (at(2026, 12, 24, 8, 0), "early"))   # past today: tomorrow
        self.assertEqual(team.deadline_parse("12-25 09:00 xmas", now), (at(2026, 12, 25, 9, 0), "xmas"))
        self.assertEqual(team.deadline_parse("2027-01-02 09:00 y", now), (at(2027, 1, 2, 9, 0), "y"))
        for bad in ("", "ship it", "25:00 x", "14:30", "13-45 09:00 x"):
            self.assertIsNone(team.deadline_parse(bad, now), bad)

    def test_add_list_done(self):
        when = (datetime.datetime.now() + datetime.timedelta(minutes=30)).strftime("%H:%M")
        self.run_cmd("A", "add", f"{when} demo")
        self.assertEqual([x["what"] for x in team.deadlines_of("A")], ["demo"])
        self.assertIn("demo", self.run_cmd("A", "list"))
        self.run_cmd("A", "done", team.deadlines_of("A")[0]["id"])
        self.assertEqual(team.deadlines_of("A"), [])

    def test_code_drops_the_long_past(self):
        p = team._deadline_path(self.a)
        now = time.time()
        team._put(p, json.dumps([{"id": "1", "at": now - 7200, "what": "old", "done": False},
                                  {"id": "2", "at": now - 600, "what": "just over", "done": False},
                                  {"id": "3", "at": now + 600, "what": "done", "done": True}]))
        self.assertEqual([x["what"] for x in team.deadlines_of("A")], ["just over"])

    def test_teams_are_isolated(self):
        self.run_cmd("A", "add", "23:59 only a")
        self.assertEqual(team.deadlines_of("B"), [])
        self.assertFalse(os.path.exists(team._deadline_path(self.b)))

    def test_a_bad_file_is_no_deadlines(self):
        team._put(team._deadline_path(self.a), "{not json")
        self.assertEqual(team.deadlines_of("A"), [])

    def test_foreign_write_refused(self):
        self.assertNotIn("deadline", team.CROSS_TEAM_OK)


if __name__ == "__main__":
    unittest.main()
