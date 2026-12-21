import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_dp", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(team)


class DeployRecordTest(unittest.TestCase):
    def test_stage_done_passes_earlier_ones_and_progress_runs(self):
        with tempfile.TemporaryDirectory() as d:
            team.deploy_record(d, "dev", "dev1", "deploy", now=100)
            r = team.deploys_of(d)["releases"][0]
            self.assertEqual([r["stages"][k]["state"] for k in ("commit", "merge", "deploy")], ["done"] * 3)
            team.deploy_record(d, "dev", "dev1", "verify", progress="12/40", now=200)
            v = team.deploys_of(d)["releases"][0]["stages"]["verify"]
            self.assertEqual((v["state"], v["n"], v["of"]), ("run", 12, 40))
            team.deploy_record(d, "dev", "dev1", "verify", "fail", progress="38/40", now=300)
            self.assertEqual(team.deploys_of(d)["releases"][0]["stages"]["verify"]["state"], "fail")

    def test_items_replace_by_first_word_and_hold_turns_into_item(self):
        with tempfile.TemporaryDirectory() as d:
            team.deploy_record(d, "dev", "r2", holds=["T1 first"])
            team.deploy_record(d, "dev", "r2", items=["T1 first, done"], holds=["T2 two"])
            items = team.deploys_of(d)["releases"][0]["items"]
            self.assertEqual([(i["text"], i["held"]) for i in items], [("T1 first, done", False), ("T2 two", True)])

    def test_own_stages_and_unknown_stage(self):
        with tempfile.TemporaryDirectory() as d:
            team.deploy_record(d, "store", "1.2", "review", stages="build,review,live")
            self.assertEqual(team.deploys_of(d)["lanes"]["store"]["stages"], ["build", "review", "live"])
            with self.assertRaises(SystemExit):
                team.deploy_record(d, "store", "1.2", "merge")

    def test_keeps_the_newest_per_lane(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(team.DEPLOY_KEEP + 5):
                team.deploy_record(d, "dev", f"r{i}", "commit", now=1000 + i)
            team.deploy_record(d, "prod", "p1", "commit")
            ids = [r["id"] for r in team.deploys_of(d)["releases"] if r["lane"] == "dev"]
            self.assertEqual(len(ids), team.DEPLOY_KEEP)
            self.assertNotIn("r0", ids)
            self.assertIn("r34", ids)

    def test_lead_prompt_names_the_command(self):
        t = team.load(os.path.join(BIN, "..", "share", "teams", "web-app"))
        lead = next(r for r in t["role"] if r["lead"])
        self.assertIn("hivemux team deploy", team.build_prompt("p", "/tmp/p", t, lead))


class DeployCloseTest(unittest.TestCase):
    def test_close_marks_the_record_and_keeps_it(self):
        with tempfile.TemporaryDirectory() as d:
            team.deploy_record(d, "dev", "dev1", "merge", now=100)
            old, team.project = team.project, lambda s: (s, d)
            try:
                team.deploy_close("x", "dev", "dev1")
                self.assertTrue(team.deploys_of(d)["releases"][0]["closed"])
                with self.assertRaises(SystemExit):
                    team.deploy_close("x", "dev", "nope")
            finally:
                team.project = old


if __name__ == "__main__":
    unittest.main()
