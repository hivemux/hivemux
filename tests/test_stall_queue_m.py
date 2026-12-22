"""Review of ccc45f6 (lead) M1-M3, M6: deploy progress beats the queue stage, a stage's own timeout is the floor, a dead run's stage
is dropped once, the lead's open records at every SessionStart source."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, sys, time, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_stall_step3a import Stall as Base, team, hivemux_queue


class M(Base):
    def qd(self):
        return os.path.join(self.d, ".hivemux", "queue")

    def test_m1_deploy_progress_bumps_the_queue_beat(self):
        now = int(time.time())
        self.state(stage="ship", item="dev1:x", since=now - 400, beat=now - 400)
        self.assertEqual(len(team.stalls(self.d, now)), 1)
        team.deploy_record(self.d, "dev", "abc12345", "deploy", "run", progress="3/10")
        self.assertGreaterEqual(hivemux_queue._load(self.qd())["beat"], now)
        self.assertEqual(team.stalls(self.d, now), [])

    def test_m1_another_lane_does_not_beat(self):
        now = int(time.time())
        self.state(stage="ship", item="x", since=now - 400, beat=now - 400)
        team.deploy_record(self.d, "web", "r1", "deploy", "run", progress="1/2")
        self.assertEqual(hivemux_queue._load(self.qd())["beat"], now - 400)

    def test_m2_no_history_uses_the_stage_timeout_as_floor(self):
        now = time.time()
        self.state(stage="test", item="x", since=now - 400, beat=now - 400, stage_secs={})
        self.assertEqual(team.stalls(self.d, now), [])          # test_timeout 3600 by default
        self.state(stage="test", item="x", since=now - 4000, beat=now - 4000, stage_secs={})
        self.assertEqual(len(team.stalls(self.d, now)), 1)

    def test_m2_a_stage_another_run_left_is_not_a_sample(self):
        q = self.q()
        os.makedirs(self.qd(), exist_ok=True)
        q.save_state({"stage": "test", "since": int(time.time()) - 86400, "beat": 1, "run_id": "old"})
        self.assertEqual(q.run(), q.run())                        # drives run(); nothing queued
        self.assertNotIn("test", q.state().get("stage_secs", {}))

    def test_m2_a_live_process_beats_during_sh(self):
        q = self.q()
        q.stage("test", "x")
        beats = []
        q.beat = lambda: beats.append(1)
        old = hivemux_queue.threading.Event.wait
        hivemux_queue.threading.Event.wait = lambda self_, t=None: (time.sleep(0.05) or self_.is_set()) if t == 30 else old(self_, t)
        try:
            rc, _ = q.sh("sleep 0.4", self.d, 10)
        finally:
            hivemux_queue.threading.Event.wait = old
        self.assertEqual(rc, 0)
        self.assertGreaterEqual(len(beats), 2)

    def test_m3_a_dead_run_is_reported_once_and_its_stage_cleared(self):
        sent = []
        team.send_msg = lambda session, to, text, frm="", kind="action", at=0: sent.append((to, text, kind))
        now = time.time()
        self.state(alive=False, stage="test", item="x", since=now - 60, beat=now - 60)
        self.assertFalse(team.watching_stalls(self.d))
        self.assertEqual([x.get("dead") for x in team.stalls(self.d, now)], [True])
        team.stall_follow("s", self.d)
        self.assertEqual(len(sent), 1)
        self.assertIn("queue run died in test", sent[0][1])
        self.assertNotIn("stage", hivemux_queue._load(self.qd()))
        team.stall_follow("s", self.d)
        self.assertEqual(len(sent), 1)
        self.assertFalse(team.watching_stalls(self.d))

    def test_m3_a_live_run_is_not_died(self):
        now = time.time()
        self.state(stage="test", item="x", since=now - 60, beat=now - 60)
        self.assertFalse(hivemux_queue.run_died(self.qd()))
        self.assertEqual(hivemux_queue.clear_dead(self.qd()), "")
        self.assertTrue(team.watching_stalls(self.d))

    def test_m6_open_records_failing_and_stalled_first_capped(self):
        team.deploy_record(self.d, "dev", "ok1", "commit", "done", now=int(time.time()))
        team.deploy_record(self.d, "dev", "bad", "deploy", "fail", now=int(time.time()) - 50)
        team.deploy_record(self.d, "dev", "stuck", "deploy", "run", now=int(time.time()) - 5000)
        lines = team.open_deploy_lines(self.d)
        body = [l for l in lines if l.startswith("- ")]
        self.assertIn("bad", body[0])
        self.assertIn("stuck", body[1])
        for i in range(40):
            team.deploy_record(self.d, "dev", f"n{i}", "commit", "done", now=int(time.time()) - i)
        self.assertEqual(len([l for l in team.open_deploy_lines(self.d) if l.startswith("- ")]), 25)
        self.assertEqual(team.open_deploy_lines(self.d, 3)[2:].__len__(), 3)

    def test_m6_hook_prints_for_every_source(self):
        hook = open(os.path.join(os.path.dirname(team.__file__), "hivemux-hook")).read()
        i = hook.index("open-deploys")
        self.assertNotIn("case", hook[hook.rindex("\n", 0, hook.rindex("\n", 0, i)):i].split("\n")[-1])

    def test_r1_sh_joins_its_pulse_and_a_beat_never_writes_back_an_old_stage(self):
        import threading
        q = self.q()
        before = threading.active_count()
        q.stage("test", "x")
        q.sh("true", self.d, 10)
        self.assertEqual(threading.active_count(), before)
        stop = threading.Event()
        t = threading.Thread(target=lambda: [q.beat() for _ in iter(stop.is_set, True)])
        t.start()
        try:
            for i in range(300):
                q.stage("ship" if i % 2 else "test", "x")
            q.stage("verify", "x")
        finally:
            stop.set()
            t.join()
        self.assertEqual(q.state()["stage"], "verify")

    def test_r2_two_processes_bump_and_stage_keep_valid_json_and_the_stage(self):
        import json, subprocess
        q = self.q()
        os.makedirs(self.qd(), exist_ok=True)
        q.save_state({"run_id": f"{os.getpid()}-1"})
        q.stage("test", "x")
        code = f"import sys; sys.path.insert(0, {os.path.dirname(hivemux_queue.__file__)!r}); import hivemux_queue as h\nfor _ in range(200): h.bump({self.qd()!r})"
        p = subprocess.Popen([sys.executable, "-c", code])
        for i in range(200):
            q.stage("ship" if i % 2 else "test", "x")
        q.stage("verify", "x")
        self.assertEqual(p.wait(), 0)
        with open(os.path.join(self.qd(), "state.json")) as f:
            st = json.load(f)
        self.assertEqual(st["stage"], "verify")
        self.assertEqual(st["run_id"], f"{os.getpid()}-1")

    def test_r3_a_probe_never_makes_run_busy_and_a_live_pid_is_not_died(self):
        import threading
        q = self.q()
        os.makedirs(self.qd(), exist_ok=True)
        self.state(alive=False, stage="test", since=1, beat=1)       # no run_id: probed through the lock
        stop = threading.Event()
        t = threading.Thread(target=lambda: [hivemux_queue.run_died(self.qd()) for _ in iter(stop.is_set, True)])
        t.start()
        try:
            for _ in range(20):
                self.assertNotEqual(q.run(), "busy")
        finally:
            stop.set()
            t.join()
        hivemux_queue._save(self.qd(), {"stage": "test", "beat": 1, "run_id": f"{os.getpid()}-5"})
        self.assertFalse(hivemux_queue.run_died(self.qd()))           # the pid lives: no lock probe at all
        hivemux_queue._save(self.qd(), {"stage": "test", "beat": 1, "run_id": "99999999-5"})
        self.assertTrue(hivemux_queue.run_died(self.qd()))

    def test_l6_time_scale_counts_only_in_tests(self):
        os.environ["HIVEMUX_TIME_SCALE"] = "50"
        try:
            self.assertEqual(team.time_scale(), 50)
            test = os.environ.pop("HIVEMUX_TEST")
            try:
                self.assertEqual(team.time_scale(), 1)
            finally:
                os.environ["HIVEMUX_TEST"] = test
        finally:
            os.environ.pop("HIVEMUX_TIME_SCALE", None)


if __name__ == "__main__":
    unittest.main()
