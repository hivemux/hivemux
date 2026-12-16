import contextlib, importlib.machinery, importlib.util, io, os, sys, tempfile, unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
_l = importlib.machinery.SourceFileLoader("hmteam_setup_tpl", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_setup_tpl", _l)); _l.exec_module(T)


class SetupFromTemplate(unittest.TestCase):
    def test_template_plus_wizard_pick_makes_the_team(self):
        # what the team page does for a project with no team: the wizard's pick on top of the web-app template
        with tempfile.TemporaryDirectory() as d:
            plan = {"template": "web-app", "name": "Shop team",
                    "roles": [{"id": "planner", "name": "Planner", "lead": True},
                              {"id": "dev", "name": "Dev"},
                              {"id": "qa", "name": "QA", "readonly": True}]}
            with mock.patch.object(T, "project", lambda s: ("proj", d)), \
                 mock.patch.object(T, "pin_folder", lambda *a: None), \
                 mock.patch.object(T, "exclude", lambda *a: None), \
                 mock.patch.object(T, "remark", lambda *a: None), \
                 contextlib.redirect_stdout(io.StringIO()):
                T.assist_apply("proj", plan, {"asks": ["a shop"], "analysis": "3 roles"})
            team = T.load(T.team_dir(d))
            self.assertEqual([r["id"] for r in team["role"]], ["planner", "dev", "qa"])
            self.assertEqual([r["id"] for r in team["role"] if r["lead"]], ["planner"])
            self.assertEqual(team["name"], "Shop team")
            for r in team["role"]:
                self.assertTrue(os.path.isfile(os.path.join(T.team_dir(d), "roles", r["id"] + ".md"))
                                or os.path.isfile(os.path.join(T.team_dir(d), "roles", r["id"] + ".en.md")))
            self.assertFalse(os.path.exists(os.path.join(T.team_dir(d), "roles", "marketer.en.md")))
            with open(T.setup_path(d)) as f:
                self.assertIn("3 roles", f.read())


if __name__ == "__main__":
    unittest.main()
