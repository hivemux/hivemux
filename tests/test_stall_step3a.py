"""Step 3a: queue heartbeat + stall (B), open deploy record stall (J4), merged notice from the remote (K3)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, json, os, subprocess, sys, tempfile, time, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_s3a", os.path.join(BIN, "hivemux-team"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(team)
import hivemux_queue


def git(d, *a):
    return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a], capture_output=True, text=True).stdout.strip()


class Stall(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, ".hivemux", "queue"))
        self.conf('[queue]\nqa = ["qa"]\n')
        os.environ.pop("HIVEMUX_TIME_SCALE", None)

    def tearDown(self):
        os.environ.pop("HIVEMUX_TIME_SCALE", None)
        self.release()

    def release(self):
        lk, self._lk = getattr(self, "_lk", None), None
        if lk:
            lk.close()

    def conf(self, extra):
        open(os.path.join(self.d, ".hivemux", "team.toml"), "w").write('[[role]]\nid = "lead"\nlead = true\n[[role]]\nid = "qa"\n' + extra)

    def state(self, alive=True, **kw):
        """A stage is set by a run that holds run.lock (alive=False: a dead run); two samples unless given, so the 5 min floor applies"""
        if kw.get("stage") and "stage_secs" not in kw:
            kw["stage_secs"] = {kw["stage"]: [1, 1]}
        json.dump(kw, open(os.path.join(self.d, ".hivemux", "queue", "state.json"), "w"))
        self.release()
        if kw.get("stage") and alive:
            import fcntl
            self._lk = open(os.path.join(self.d, ".hivemux", "queue", "run.lock"), "a")
            fcntl.flock(self._lk, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def q(self):
        return hivemux_queue.Queue(self.d, {}, os.path.join(self.d, "tip"))

    def test_stage_keeps_heartbeat_and_the_last_five_durations(self):
        q = self.q()
        for i in range(7):
            q.stage("test", "dev1:x")
            st = q.state()
            st["since"] -= 10
            q.save_state(st)
        q.stage("")
        st = q.state()
        self.assertNotIn("stage", st)
        self.assertEqual(len(st["stage_secs"]["test"]), 5)
        q.stage("ship", "dev1:x")
        self.assertEqual(q.state()["stage"], "ship")
        self.assertEqual(q.state()["item"], "dev1:x")

    def test_queue_stall_needs_five_minutes_or_twice_the_median(self):
        now = time.time()
        self.state(stage="test", item="dev1:x", since=now - 400, beat=now - 400)
        self.assertEqual([x["kind"] for x in team.stalls(self.d, now)], ["queue"])
        self.state(stage="test", item="dev1:x", since=now - 400, beat=now - 400, stage_secs={"test": [300, 300, 300]})
        self.assertEqual(team.stalls(self.d, now), [])
        self.state(stage="test", item="dev1:x", since=now - 700, beat=now - 700, stage_secs={"test": [300, 300, 300]})
        self.assertEqual(len(team.stalls(self.d, now)), 1)

    def test_time_scale_shrinks_the_five_minutes(self):
        os.environ["HIVEMUX_TIME_SCALE"] = "50"
        now = time.time()
        self.state(stage="test", since=now - 8, beat=now - 8)
        self.assertEqual(len(team.stalls(self.d, now)), 1)
        self.state(stage="test", since=now - 3, beat=now - 3)
        self.assertEqual(team.stalls(self.d, now), [])

    def test_no_queue_section_no_queue_stall(self):
        self.conf("")
        now = time.time()
        self.state(stage="test", since=now - 4000, beat=now - 4000)
        self.assertEqual(team.stalls(self.d, now), [])

    def test_open_deploy_record_stall_reset_and_closed(self):
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", now=1000)
        self.assertEqual(team.stalls(self.d, 1000 + 1700), [])
        s = team.stalls(self.d, 1000 + 1900)
        self.assertEqual(s[0]["kind"], "deploy")
        self.assertEqual(s[0]["mins"], 31)
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", progress="1/2", now=2000)
        self.assertEqual(team.stalls(self.d, 2000 + 1700), [])
        team.deploy_close_in(self.d, "dev", "r1", "dropped")
        self.assertTrue(team.deploys_of(self.d)["releases"][0].get("closed"))
        self.assertEqual(team.stalls(self.d, 2000 + 9000), [])

    def test_follow_wakes_the_lead_once_per_beat(self):
        sent = []
        team.send_msg = lambda session, to, text, frm="", kind="action", at=0: sent.append((to, text))
        now = time.time()
        self.state(stage="test", item="dev1:x", since=now - 400, beat=now - 400)
        self.assertTrue(team.stall_follow("s", self.d))
        self.assertTrue(team.stall_follow("s", self.d))
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][0], "lead")
        self.assertTrue(sent[0][1].startswith("Stalled:"))
        self.state(stage="test", item="dev1:x", since=now - 400, beat=now - 399)    # a new heartbeat, stalled again
        team.stall_follow("s", self.d)
        self.assertEqual(len(sent), 2)

    def test_lead_start_text_lists_open_records_only_for_the_lead(self):
        team.deploy_record(self.d, "dev", "r1", "deploy", "run", now=1000)
        t = team.load(team.team_dir(self.d))
        lead = next(r for r in t["role"] if r.get("lead"))
        other = next(r for r in t["role"] if not r.get("lead"))
        for r in (lead, other):         # printed once, by the hook; the start note does not repeat it (N1)
            self.assertNotIn("dev r1", open(team.start_note("s", self.d, t, r)[0]).read())
        self.assertTrue(any("dev r1" in l for l in team.open_deploy_lines(self.d)))
        team.role_of = lambda pane: ("s", self.d, t, lead if pane == "%1" else other)
        import io, contextlib
        for pane, want in (("%1", True), ("%2", False)):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                team.main(["open-deploys", pane])
            self.assertEqual("dev r1" in buf.getvalue(), want)


class OnMain(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.remote, self.work = os.path.join(self.t, "r.git"), os.path.join(self.t, "w")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.remote])
        subprocess.run(["git", "clone", "-q", self.remote, self.work], capture_output=True)
        git(self.work, "checkout", "-q", "-b", "main")
        git(self.work, "commit", "-q", "--allow-empty", "-m", "a")
        git(self.work, "push", "-q", "origin", "main")
        os.makedirs(os.path.join(self.work, ".hivemux", "queue"))
        self.q = hivemux_queue.Queue(self.work, {"base": "main"}, os.path.join(self.t, "tip"))

    def test_pushed_tip_is_on_main_and_the_hash_is_the_remotes(self):
        git(self.work, "commit", "-q", "--allow-empty", "-m", "b")
        git(self.work, "push", "-q", "origin", "main")
        self.assertEqual(self.q.on_main(git(self.work, "rev-parse", "HEAD")), git(self.remote, "rev-parse", "--short", "main"))

    def test_local_only_commit_is_not_on_main(self):
        git(self.work, "commit", "-q", "--allow-empty", "-m", "local")
        self.assertIs(self.q.on_main(git(self.work, "rev-parse", "HEAD")), False)

    def test_no_remote_says_nothing(self):
        git(self.work, "remote", "remove", "origin")
        self.assertIsNone(self.q.on_main("HEAD"))

    def test_switch_off(self):
        self.q.cfg["main_check"] = False
        self.assertIsNone(self.q.on_main("HEAD"))


if __name__ == "__main__":
    unittest.main()
