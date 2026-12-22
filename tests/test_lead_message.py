"""`lead/message` (docs/remote-seam.md §4, check 8d): the phone's message to the named project's lead, and only to it"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, json, os, sys, tempfile, unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_lm", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(team)
lo = importlib.machinery.SourceFileLoader("hmoffice_lm", os.path.join(BIN, "hivemux-office"))
office = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmoffice_lm", lo)); lo.exec_module(office)


class LeadMessage(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.folders = {s: os.path.join(self.d, s) for s in ("A", "B", "C")}
        for f in self.folders.values():
            os.makedirs(f)
        self.roles = {"A": [{"id": "lead", "lead": True}], "B": [{"id": "lead", "lead": True}], "C": [{"id": "dev", "lead": False}]}
        self.typed = []
        self.free = True

        def project(s):
            if s not in self.folders:
                team.die("No such project")
            return s, self.folders[s]

        def type_in(pane, text, free=False):
            if not self.free:
                return False
            self.typed.append((pane, text))
            return True
        patches = [mock.patch.object(team, "project", side_effect=project),
                   mock.patch.object(team, "load", side_effect=lambda d: {"role": self.roles[os.path.basename(d)]}),
                   mock.patch.object(team, "team_dir", side_effect=lambda f: f),
                   mock.patch.object(team, "panes", side_effect=lambda s: [{"role": r["id"], "cmd": "claude", "pane": "%" + s} for r in self.roles[s]]),
                   mock.patch.object(team, "type_in", side_effect=type_in),
                   mock.patch.object(team, "inbox_kick")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def waiting(self, s, role="lead"):
        return [m["body"] for m in team.inbox_of(s)[0].waiting(role)]

    def test_resting_lead_gets_it_once_from_the_phone(self):
        r = team.lead_message("A", "ship it")
        self.assertFalse(r["queued"])
        self.assertEqual(len(self.typed), 1)
        self.assertRegex(self.typed[0][1], r"^\[m[0-9a-f]+\] from user/phone: \(sent from phone\) ship it$")

    def test_working_lead_queues_and_nothing_is_typed(self):
        self.free = False
        r = team.lead_message("A", "later")
        self.assertTrue(r["queued"])
        self.assertEqual(self.typed, [])
        self.assertEqual(self.waiting("A"), ["(sent from phone) later"])

    def test_control_characters_go_newline_and_key_names_stay(self):
        team.lead_message("A", "a\x1b[31mb\rEnter\nC-c\x00\x7f")
        self.assertEqual(self.waiting("A"), ["(sent from phone) a[31mbEnter\nC-c"])

    def test_bidi_and_zero_width_characters_go_too(self):
        team.lead_message("A", "a\u202eb\u200bc\u2066d\u2069e\ufeff")
        self.assertEqual(self.waiting("A"), ["(sent from phone) abcde"])

    def test_cut_at_2000_and_empty_refused(self):
        team.lead_message("A", "x" * 3000)
        self.assertEqual(len(self.waiting("A")[0]), len("(sent from phone) ") + 2000)
        for bad in ("", "  \n ", "\x1b\r", None):
            with self.assertRaises(SystemExit):
                team.lead_message("A", bad)

    def test_two_teams_goes_to_the_named_project_only(self):
        team.lead_message("A", "for a")
        self.assertEqual(self.waiting("B"), [])
        team.lead_message("B", "for b")
        self.assertEqual(self.waiting("A"), ["(sent from phone) for a"])
        self.assertEqual(self.waiting("B"), ["(sent from phone) for b"])

    def test_no_lead_or_unknown_project_is_an_error_and_sends_nothing(self):
        for p in ("C", "nosuch"):
            with self.assertRaises(SystemExit):
                team.lead_message(p, "hi")
        self.assertEqual(self.typed, [])

    def test_through_the_post_verb(self):
        office.teams = team
        r = office.team_post("lead/message", {"project": "A", "text": "hi"})
        self.assertTrue(r["ok"])
        self.assertIn("queued", r)
        self.assertRegex(r["id"], r"^m[0-9a-f]+$")
        bad = office.team_post("lead/message", {"project": "C", "text": "hi"})
        self.assertFalse(bad["ok"])
        self.assertTrue(bad["say"])


if __name__ == "__main__":
    unittest.main()
