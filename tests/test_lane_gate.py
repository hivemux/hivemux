"""C ship gate per lane (require commands, blocking watches, override) and J3 follow of an external deploy."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import contextlib, io, importlib.machinery, importlib.util, json, os, shutil, sys, tempfile, time, unittest

sys.path.insert(0, os.path.dirname(__file__))
import test_queue
hq = test_queue.hq

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
loader = importlib.machinery.SourceFileLoader("hivemux_team_gate", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_team_gate", loader))
loader.exec_module(team)


class Timeout(unittest.TestCase):
    def test_a_command_that_times_out_loses_its_whole_process_group(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        mark = os.path.join(d, "late")
        rc, out = hq.sh(f"(sleep 3; echo x > {mark}) & sleep 30", d, 1)
        self.assertEqual(rc, 124)
        self.assertIn("timed out", out)
        time.sleep(4)
        self.assertFalse(os.path.exists(mark))      # the background child died with the group, it did not write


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

    def test_a_hold_before_stacking_costs_nothing_and_keeps_ship_now(self):
        q = self.gq(ship="true", blocked=lambda lane: [("smoke", 5, "boom")])
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a")
        q.ship_now()
        self.assertTrue(q.run().startswith("gate blocks"))
        self.assertTrue(q.run().startswith("gate blocks"))
        self.assertEqual(len(self.stages), 2)                   # one card for the hold, not one per run, no restack
        self.assertIn("ship_now", q.state())
        self.assertIn("held", q.status_line())

    def test_a_watch_failure_whose_first_line_varies_is_told_and_carded_once(self):
        line = [0]

        def blocked(lane):
            line[0] += 1
            return [("smoke", 100, f"boom {line[0]}")]
        q = self.gq(ship="true", lead="lead", blocked=blocked)
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a")
        for _ in range(3):
            q.run()
        self.assertEqual(len([1 for r, t in self.said if "holds the ship" in t]), 1)
        self.assertEqual(len(self.stages), 2)

    def test_held_is_cleared_when_the_watch_passes_even_with_nothing_queued(self):
        fails = [("smoke", 100, "boom")]
        q = self.gq(ship="true", blocked=lambda lane: fails)
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a")
        q.run()
        self.assertIn("held", q.status_line())
        fails.clear()
        os.remove(os.path.join(q.q, "r1__t1.msg"))
        self.assertEqual(q.run(), "idle")
        self.assertNotIn("held", q.status_line())

    def test_a_held_require_batch_is_not_stacked_again_before_retry_after(self):
        q = self.gq(ship="true", lanes={"dev": {"require": ["false"]}})
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a")
        built = []
        keep = q.build
        q.build = lambda *a, **k: built.append(1) or keep(*a, **k)
        q.run()
        q.run()
        q.run()
        self.assertEqual(len(built), 1)

    def test_a_held_require_writes_one_card_for_a_batch(self):
        q = self.gq(ship="true", lanes={"dev": {"require": ["false"]}})
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a")
        q.run()
        n = len(self.stages)
        q.run()
        self.assertEqual(len(self.stages), n)

    def test_require_runs_in_the_stacked_tip_with_the_ship_env(self):
        out = os.path.join(self.t, "req.txt")
        q = self.gq(ship="true", url="http://x", lanes={"dev": {"require": [f'git rev-parse HEAD > {out}; echo $QUEUE_TIP $BASE_URL $QUEUE_LANE >> {out}']}})
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a")
        self.assertTrue(q.run().startswith("shipped"))
        head, env = open(out).read().splitlines()
        self.assertEqual(env.split(), [head, "http://x", "dev"])

    def test_an_override_is_kept_on_the_release_line(self):
        q = self.gq(ship="true", blocked=lambda lane: [("smoke", 5, "boom")])
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a")
        q.override("smoke", "known flake")
        self.assertTrue(q.run().startswith("shipped"))
        self.assertTrue(any(x[1] == "commit" and "override smoke: known flake" in x[2] for x in self.stages))

    def test_another_lane_is_not_held(self):
        q = self.gq(ship="true", lane="stage", blocked=lambda lane: [("smoke", 1, "x")] if lane == "dev" else [])
        self.submit(q, "r1", {"a.txt": "1\n2\nA\n"}, "Fix: a")
        self.assertTrue(q.run().startswith("shipped"))


class Follow(unittest.TestCase):
    def blocking_watch(self, folder, name="smoke", cmd="exit 1", **kw):
        w = {"name": name, "role": "lead", "run": cmd, "mark": "", "until": int(time.time()) + 999, "every": 60, "at": "", "days": "", "cwd": folder,
             "blocks": "dev", "on": True, "made": 1, "due": 0, "last_mark": None, "runs": 0, "last": None, "wake": None}
        w.update(kw)
        os.makedirs(team.watch_dir(folder), exist_ok=True)
        team._watch_write(os.path.join(team.watch_dir(folder), name + ".json"), w)

    def once(self, folder, name="smoke"):
        path = os.path.join(team.watch_dir(folder), name + ".json")
        w = team._watch_read(path)
        w["due"] = 0
        team._watch_write(path, w)
        return team._watch_once(folder, path, int(time.time()))

    def test_a_blocking_watch_holds_through_reruns_stop_and_mark_errors_until_a_pass(self):
        self.blocking_watch(self.f)
        self.once(self.f)
        first = team.watch_blocking(self.f, "dev")
        self.assertEqual([x[0] for x in first], ["smoke"])
        self.once(self.f)
        self.assertEqual(team.watch_blocking(self.f, "dev")[0][1], first[0][1])      # the same failure keeps its time: an override holds
        team.watch_stop(self.f, "smoke")
        self.assertEqual(len(team.watch_blocking(self.f, "dev")), 1)                 # stopping does not open the lane
        self.assertEqual(team.watch_blocking(self.f, "other"), [])
        path = os.path.join(team.watch_dir(self.f), "smoke.json")
        w = team._watch_read(path)
        w["last"] = {"at": 1, "how": "mark-error", "line": "x"}
        team._watch_write(path, w)
        self.assertEqual(len(team.watch_blocking(self.f, "dev")), 1)                 # nor a mark error
        self.blocking_watch(self.f, cmd="true", fail_since=first[0][1])
        self.once(self.f)
        self.assertEqual(team.watch_blocking(self.f, "dev"), [])

    def test_a_failure_keeps_its_time_across_runs_in_the_same_second(self):
        self.blocking_watch(self.f)
        path = os.path.join(team.watch_dir(self.f), "smoke.json")
        team._watch_once(self.f, path, 1000)
        w = team._watch_read(path)
        w["due"] = 0
        team._watch_write(path, w)
        team._watch_once(self.f, path, 1001)
        self.assertEqual(team.watch_blocking(self.f, "dev")[0][1], 1000)

    def test_a_blocking_watch_with_a_broken_mark_holds_the_lane(self):
        self.blocking_watch(self.f, cmd="true", mark="exit 7")
        self.once(self.f)
        self.assertEqual([x[0] for x in team.watch_blocking(self.f, "dev")], ["smoke"])

    def test_a_stopped_blocking_watch_that_holds_is_not_pruned_and_says_stopped(self):
        self.blocking_watch(self.f)
        self.once(self.f)
        team.watch_stop(self.f, "smoke")
        path = os.path.join(team.watch_dir(self.f), "smoke.json")
        w = team._watch_read(path)
        w["ended"] = {"at": 1, "why": "stopped"}
        team._watch_write(path, w)
        got = team.watch_blocking(self.f, "dev")
        self.assertEqual(len(got), 1)
        self.assertIn("stopped", got[0][2])

    def test_the_wake_of_a_blocking_watch_says_override_not_stop(self):
        self.blocking_watch(self.f)
        self.once(self.f)
        text = team._watch_read(os.path.join(team.watch_dir(self.f), "smoke.json"))["wake"]["text"]
        self.assertIn("override", text)
        self.assertNotIn("or stop the watch", text)

    def test_a_follow_run_is_capped_at_half_an_hour(self):
        seen = []
        keep, team._sh = team._sh, lambda cmd, cwd, timeout, *a, **k: seen.append(timeout) or (0, "")
        self.addCleanup(setattr, team, "_sh", keep)
        self.blocking_watch(self.f, cmd="true", follow={"lane": "dev", "rel": "r1", "sha": "a"}, until=int(time.time()) + 99999)
        try:
            self.once(self.f)
        except Exception:
            pass
        self.assertEqual(seen[:1], [1800])

    def test_add_keeps_the_hold_of_a_failing_watch_and_checks_the_lane(self):
        self.blocking_watch(self.f)
        self.once(self.f)
        at = team.watch_blocking(self.f, "dev")[0][1]
        keep = {k: getattr(team, k) for k in ("project", "load", "team_dir", "watch_runner")}
        self.addCleanup(lambda: [setattr(team, k, v) for k, v in keep.items()])
        team.project = lambda s=None: ("s", self.f)
        team.team_dir = lambda folder: os.path.join(folder, ".hivemux")
        team.load = lambda d, **k: {"role": [{"id": "lead", "lead": True, "worktree": False}], "queue": {"lane": "dev"}}
        team.watch_runner = lambda folder: None
        with contextlib.redirect_stdout(io.StringIO()):
            team.watch_add(None, "smoke", "exit 1", rid="lead")                 # re-add without --blocks
            self.assertEqual(team.watch_blocking(self.f, "dev")[0][1], at)
            team.watch_add(None, "smoke", "exit 1", rid="lead", blocks="dev")
            self.assertEqual(team.watch_blocking(self.f, "dev")[0][1], at)
            with self.assertRaises(SystemExit):
                team.watch_add(None, "other", "true", rid="lead", blocks="prod")      # a lane the queue does not ship

    def test_the_override_of_a_real_watch_survives_its_next_run(self):
        self.blocking_watch(self.f)
        self.once(self.f)
        at = team.watch_blocking(self.f, "dev")[0][1]
        t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, t, True)
        q = hq.Queue(t, {"lane": "dev", "base": "main"}, os.path.join(t, "tip"), log=lambda s: None, blocked=lambda lane: team.watch_blocking(self.f, lane))
        q.override("smoke", "known")
        self.once(self.f)
        self.assertEqual(q.watch_bad("dev"), [])

    def test_two_teams_do_not_see_each_others_watches_or_follows(self):
        other = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, other, True)
        self.blocking_watch(self.f)
        self.once(self.f)
        self.assertEqual(team.watch_blocking(other, "dev"), [])
        team.deploy_follow_start(self.f, "dev", "r1", "abc")
        self.assertFalse(os.path.exists(team.watch_dir(other)))

    def test_follow_quotes_the_release_and_two_names_stay_two_watches(self):
        out = os.path.join(self.f, "rel.txt")
        team.deploy_lane_conf = lambda folder, lane: {"follow": f'printf %s "$REL" > {out}; touch "{self.f}/$SHA.sha"'}
        rel = "a'b\";$(touch " + os.path.join(self.f, "X") + ")`touch " + os.path.join(self.f, "X") + "`"
        name = team.deploy_follow_start(self.f, "dev", rel, "abc")
        self.run_once(name)
        self.assertEqual(open(out).read(), rel)
        self.assertFalse(os.path.exists(os.path.join(self.f, "X")))
        a = team.deploy_follow_start(self.f, "dev", "v1.2", "abc")
        b = team.deploy_follow_start(self.f, "dev", "v1-2", "abc")
        self.assertNotEqual(a, b)
        self.assertEqual(team.deploy_follow_start(self.f, "dev", "v1.2", "abc"), a)
        self.assertEqual(len([x for x in self.rec if x[3] == "run"]), 3)

    def test_a_follow_starts_for_a_release_the_queue_recorded_itself(self):
        import subprocess
        g = lambda *a: subprocess.run(["git", "-C", self.f, "-c", "user.name=d", "-c", "user.email=d@d", *a], capture_output=True, text=True).stdout.strip()
        g("init", "-q", "-b", "main")
        g("commit", "-q", "--allow-empty", "-m", "one")
        first = g("rev-parse", "HEAD")
        g("commit", "-q", "--allow-empty", "-m", "two")
        head = g("rev-parse", "HEAD")
        team.deploy_lane_conf = lambda folder, lane: {"follow": "exit 3"}
        keep = {k: getattr(team, k) for k in ("deploys_path", "deploy_follow_lane", "deploy_hints", "deploy_out_stage")}
        self.addCleanup(lambda: [setattr(team, k, v) for k, v in keep.items()])
        team.deploy_follow_lane = lambda t, d: "dev"
        team.deploy_hints = lambda folder, lane: {}
        os.makedirs(os.path.join(self.f, ".hivemux"), exist_ok=True)
        team._deploy_write(team.deploys_path(self.f), {"seen": {"dev": first}, "lanes": {"dev": {"stages": ["merge", "deploy", "verify"]}},
                                                       "releases": [{"lane": "dev", "id": head[:8], "commit": head, "stages": {"merge": {"state": "done"}, "deploy": {"state": "done"}}, "items": [], "start": 1}]})
        team.deploy_follow_base(self.f)
        self.assertTrue(any(n.startswith("follow-dev") for n in os.listdir(team.watch_dir(self.f))))

    def test_a_follow_that_runs_out_of_time_is_not_a_failed_deploy(self):
        name = team.deploy_follow_start(self.f, "dev", "r1", "abc")
        keep, team._sh = team._sh, lambda *a, **k: (124, "")
        self.addCleanup(setattr, team, "_sh", keep)
        self.run_once(name)
        self.assertEqual(self.rec[-1][3], "run")
        self.assertTrue(team._watch_read(os.path.join(team.watch_dir(self.f), name + ".json"))["on"])

    def setUp(self):
        self.f = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.f, True)
        os.makedirs(os.path.join(self.f, ".hivemux"))
        open(os.path.join(self.f, ".hivemux", "team.toml"), "w").write(
            '[[role]]\nid = "lead"\nlead = true\n[deploy.lanes.dev]\nfollow = \'test "$REL" = r1\'\n')
        self.rec = []
        self.keep = {k: getattr(team, k) for k in ("deploy_record", "watch_runner", "load", "team_dir")}
        team.deploy_record = lambda folder, lane, rel, stage="", state="", **k: self.rec.append((lane, rel, stage, state, k.get("detail", "")))
        team.watch_runner = lambda folder: None
        team.team_dir = lambda folder: os.path.join(folder, ".hivemux")
        team.load = lambda d, **k: {"role": [{"id": "lead", "lead": True}]}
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

    def test_a_stage_the_queue_already_finished_is_not_run_again_by_follow(self):
        for state, expect_run in (("done", False), ("fail", False), ("run", True)):
            self.rec.clear()
            os.makedirs(os.path.dirname(team.deploys_path(self.f)), exist_ok=True)
            json.dump({"releases": [{"lane": "dev", "id": "q" + state, "stages": {"deploy": {"state": state, "at": 1}}}]}, open(team.deploys_path(self.f), "w"))
            name = team.deploy_follow_start(self.f, "dev", "q" + state, "abc")
            self.assertTrue(name)
            self.assertEqual(any(x[2:4] == ("deploy", "run") for x in self.rec), expect_run, state)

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
