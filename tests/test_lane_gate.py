"""C ship gate per lane (require commands, blocking watches, override) and J3 follow of an external deploy."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, json, os, sys, tempfile, time, unittest

sys.path.insert(0, os.path.dirname(__file__))
import test_queue
hq = test_queue.hq

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
loader = importlib.machinery.SourceFileLoader("hivemux_team_gate", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_team_gate", loader))
loader.exec_module(team)


class Gate(test_queue.QueueTest):
    def gq(self, blocked=None, **cfg):
        cfg.setdefault("base", "main")
        cfg.setdefault("lane", "dev")
        return hq.Queue(self.repo, cfg, os.path.join(self.t, "tip"), say=lambda r, t, *a: self.said.append((r, t)),
                        deploy=lambda *a, **k: self.stages.append(a[1:3] + (k.get("detail", ""),)), log=lambda s: None, blocked=blocked)

    def test_no_gate_config_changes_nothing(self):
        q = self.gq(ship="true")
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a")
        self.assertTrue(q.run().startswith("shipped"))

    def test_a_failing_require_command_holds_the_ship_and_a_passing_one_lets_it_go(self):
        q = self.gq(ship="echo out > $QUEUE_TIP.out", qa=["qa"], lanes={"dev": {"require": ["echo bad >&2; false"]}})
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a")
        self.assertTrue(q.run().startswith("gate blocks"))
        self.assertFalse(os.path.exists(os.path.join(self.t, "tip.out")))
        self.assertTrue(any(r == "qa" and "holds the ship" in t for r, t in self.said))
        n = len(self.said)
        self.assertTrue(q.run().startswith("gate blocks"))      # held, told once
        self.assertEqual(len(self.said), n)
        self.assertTrue(os.path.exists(os.path.join(q.q, "r1__t1.msg")))
        q.cfg["lanes"]["dev"]["require"] = ["true"]
        q.save_state({k: v for k, v in q.state().items() if k != "gate_failed"})
        self.assertTrue(q.run().startswith("shipped"))

    def test_a_failing_blocking_watch_holds_until_override_with_a_reason(self):
        fails = [("smoke", 100, "boom")]
        q = self.gq(ship="true", lead="lead", blocked=lambda lane: fails if lane == "dev" else [])
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a")
        self.assertTrue(q.run().startswith("gate blocks"))
        with self.assertRaises(ValueError):
            q.override("smoke", "")
        with self.assertRaises(ValueError):
            q.override("other", "why")
        q.override("smoke", "known flake", "lead")
        self.assertTrue(any("let the failing check smoke through" in t for r, t in self.said))
        self.assertTrue(q.run().startswith("shipped"))
        self.assertTrue(any("override smoke: known flake" in x[2] for x in self.stages))      # shown on the deploy line

    def test_a_new_failure_after_an_override_blocks_again(self):
        fails = [("smoke", 100, "boom")]
        q = self.gq(ship="true", blocked=lambda lane: fails)
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a")
        q.override("smoke", "known flake")
        fails[:] = [("smoke", 200, "boom again")]
        self.assertTrue(q.run().startswith("gate blocks"))

    def test_another_lane_is_not_held(self):
        q = self.gq(ship="true", lane="stage", blocked=lambda lane: [("smoke", 1, "x")] if lane == "dev" else [])
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a")
        self.assertTrue(q.run().startswith("shipped"))


class Follow(unittest.TestCase):
    def setUp(self):
        self.f = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.f, ".hivemux"))
        open(os.path.join(self.f, ".hivemux", "team.toml"), "w").write(
            '[[role]]\nid = "lead"\nlead = true\n[deploy.lanes.dev]\nfollow = \'test "$REL" = r1\'\n')
        self.rec = []
        self.keep = {k: getattr(team, k) for k in ("deploy_record", "watch_runner", "load", "team_dir")}
        team.deploy_record = lambda folder, lane, rel, stage="", state="", **k: self.rec.append((lane, rel, stage, state, k.get("detail", "")))
        team.watch_runner = lambda folder: None
        team.team_dir = lambda folder: os.path.join(folder, ".hivemux")
        team.load = lambda d: {"role": [{"id": "lead", "lead": True}]}
        self.keep["deploy_lane_conf"] = team.deploy_lane_conf
        self.keep["deploy_stages_of"] = team.deploy_stages_of
        team.deploy_lane_conf = lambda folder, lane: {"follow": 'test "$REL" = r1 && test "$SHA" = abc'}
        team.deploy_stages_of = lambda folder, lane: ["merge", "deploy", "verify"]

    def tearDown(self):
        for k, v in self.keep.items():
            setattr(team, k, v)

    def run_once(self, name):
        path = os.path.join(team.watch_dir(self.f), name + ".json")
        w = team._watch_read(path)
        w["due"] = 0
        team._watch_write(path, w)
        team._watch_once(self.f, path, int(time.time()))

    def test_exit_0_finishes_the_out_stage_and_ends_the_watch(self):
        name = team.deploy_follow_start(self.f, "dev", "r1", "abc")
        self.assertEqual(self.rec[-1][2:4], ("deploy", "run"))
        self.assertEqual(team.deploy_follow_start(self.f, "dev", "r1", "abc"), name)         # once
        self.run_once(name)
        self.assertEqual(self.rec[-1][2:4], ("deploy", "done"))
        self.assertFalse(team._watch_read(os.path.join(team.watch_dir(self.f), name + ".json"))["on"])

    def test_another_exit_fails_it_with_the_last_lines_and_no_wake(self):
        team.deploy_lane_conf = lambda folder, lane: {"follow": "echo build exploded; exit 1"}
        name = team.deploy_follow_start(self.f, "dev", "r2", "abc")
        self.run_once(name)
        self.assertEqual(self.rec[-1][2:4], ("deploy", "fail"))
        self.assertIn("build exploded", self.rec[-1][4])
        self.assertFalse(team._watch_read(os.path.join(team.watch_dir(self.f), name + ".json")).get("wake"))

    def test_exit_3_asks_again_and_no_follow_command_starts_nothing(self):
        team.deploy_lane_conf = lambda folder, lane: {"follow": "exit 3"}
        name = team.deploy_follow_start(self.f, "dev", "r3", "abc")
        self.run_once(name)
        w = team._watch_read(os.path.join(team.watch_dir(self.f), name + ".json"))
        self.assertTrue(w["on"])
        self.assertEqual(self.rec[-1][3], "run")
        team.deploy_lane_conf = lambda folder, lane: {}
        self.assertEqual(team.deploy_follow_start(self.f, "dev", "r4", "abc"), "")


if __name__ == "__main__":
    unittest.main()
