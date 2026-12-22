"""H3: while a watch's own run hangs, the stall check still runs (tick); a timeout still stops it."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, sys, tempfile, time, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_wt", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_wt", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)


class Tick(unittest.TestCase):
    def setUp(self):
        self.scale = team.time_scale
        team.time_scale = lambda: 50          # tick every 3 s

    def tearDown(self):
        team.time_scale = self.scale

    def test_tick_runs_while_command_runs(self):
        n = []
        t = time.time()
        rc, out = team._sh("sleep 7; echo hi", tempfile.gettempdir(), 30, tick=lambda: n.append(1))
        self.assertEqual((rc, out.strip()), (0, "hi"))
        self.assertGreaterEqual(len(n), 1)
        self.assertGreater(time.time() - t, 6)

    def test_timeout_still_stops_it(self):
        rc, _ = team._sh("sleep 30", tempfile.gettempdir(), 1, tick=lambda: None)
        self.assertEqual(rc, 124)

    def test_failing_tick_does_not_stop_the_run(self):
        def bad():
            raise RuntimeError("x")
        self.assertEqual(team._sh("sleep 4", tempfile.gettempdir(), 30, tick=bad)[0], 0)

    def test_l9_same_group_background_child_does_not_outlive_a_piped_run(self):
        self.assertEqual(team._sh("sleep 31 & echo m", tempfile.gettempdir(), 60), (0, "m\n"))
        time.sleep(0.3)
        self.assertNotIn("sleep 31", os.popen("ps -axo command").read())

    def test_no_tick_is_as_before(self):
        self.assertEqual(team._sh("echo a; exit 3", tempfile.gettempdir(), 5), (3, "a\n"))


class NoSession(unittest.TestCase):
    def test_runner_ends_when_no_session_is_found(self):
        folder = tempfile.mkdtemp()
        saved = {k: getattr(team, k) for k in ("folders", "watching_stalls", "deploy_follow_safe", "stall_follow", "time")}
        ticks = []
        team.folders = lambda: {}
        team.watching_stalls = lambda f: True        # a stale run record: watched forever before
        team.deploy_follow_safe = lambda f: ticks.append(1)
        team.stall_follow = lambda s, f: True
        def nap(n):
            if len(ticks) > 20:
                raise RuntimeError("runner did not end")
        team.time = type("T", (), {"time": staticmethod(time.time), "strftime": staticmethod(time.strftime),
                                   "sleep": staticmethod(nap)})
        try:
            team.watch_loop(folder)                 # returns, not an endless loop
        finally:
            for k, v in saved.items():
                setattr(team, k, v)
        self.assertEqual(len(ticks), team.NO_SESSION_TICKS + 1)

    def test_runner_restarts_itself_when_its_code_changes(self):
        folder = tempfile.mkdtemp()
        saved = {k: getattr(team, k) for k in ("code_sig", "folders", "deploy_follow_safe", "stall_follow", "watching_stalls")}
        execs, n = [], [0]
        def sig():
            n[0] += 1
            return "b" if n[0] > 1 else "a"   # the first call is the start; later calls differ
        team.code_sig, team.folders = sig, lambda: {}
        saved["code_error"] = team.code_error
        team.code_error = lambda: ""
        team.deploy_follow_safe, team.watching_stalls = lambda f: None, lambda f: False
        real = os.execv
        def fake(exe, argv):
            execs.append(argv)
            raise OSError("stop")
        os.execv = fake
        try:
            team.watch_loop(folder)
        finally:
            os.execv = real
            for k, v in saved.items():
                setattr(team, k, v)
        self.assertEqual(len(execs), 1)
        self.assertEqual(execs[0][-2:], ["watch-loop", folder])

    def test_a_long_watch_holds_no_other_watch(self):
        folder = tempfile.mkdtemp()
        wd = team.watch_dir(folder)
        os.makedirs(wd)
        for name, run in (("a-slow", "sleep 12"), ("b-fast", "echo ok")):
            team._watch_write(os.path.join(wd, name + ".json"), {"name": name, "role": "dev", "cwd": folder, "run": run, "every": 9999,
                                                                 "on": True, "due": 0, "until": "pass"})
        saved = {k: getattr(team, k) for k in ("folders", "deploy_follow_safe", "stall_follow", "watching_stalls", "time_scale", "runner_reload")}
        team.folders, team.deploy_follow_safe = lambda: {}, lambda f: None
        team.stall_follow, team.watching_stalls = lambda s, f: False, lambda f: False
        team.time_scale, team.runner_reload = lambda: 50, lambda sig, *a, **k: sig     # 3 s ticks; never exec over the test
        import threading
        th = threading.Thread(target=team.watch_loop, args=(folder,), daemon=True)
        th.start()
        try:
            end = time.time() + 9
            fast = slow = None
            while time.time() < end:
                fast, slow = (team._watch_read(os.path.join(wd, n + ".json")) for n in ("b-fast", "a-slow"))
                if fast.get("ended"):
                    break
                time.sleep(0.2)
            self.assertTrue(fast.get("ended"), "the quick watch ran while the slow one was still going")
            self.assertTrue(slow.get("on") and not slow.get("ended"))
        finally:
            th.join(20)
            for k, v in saved.items():
                setattr(team, k, v)

    def test_m3_watches_due_together_start_one_a_tick_and_do_not_overlap(self):
        folder = tempfile.mkdtemp()
        os.makedirs(os.path.join(folder, ".hivemux"))
        open(os.path.join(folder, ".hivemux", "team.toml"), "w").write("[watch]\nserial = true\n")
        wd = team.watch_dir(folder)
        os.makedirs(wd)
        for name in ("a", "b"):
            run = f"date +%s > {folder}/{name}.s; sleep 7; date +%s > {folder}/{name}.e"
            team._watch_write(os.path.join(wd, name + ".json"), {"name": name, "role": "dev", "cwd": folder, "run": run, "every": 9999,
                                                                 "on": True, "due": 0, "until": "pass"})
        saved = {k: getattr(team, k) for k in ("folders", "deploy_follow_safe", "stall_follow", "watching_stalls", "time_scale", "runner_reload")}
        team.folders, team.deploy_follow_safe = lambda: {}, lambda f: None
        team.stall_follow, team.watching_stalls = lambda s, f: False, lambda f: False
        team.time_scale, team.runner_reload = lambda: 50, lambda sig, *a, **k: sig
        import threading
        th = threading.Thread(target=team.watch_loop, args=(folder,), daemon=True)
        th.start()
        try:
            def val(k):
                try:
                    with open(f"{folder}/{k}") as f:
                        return int(f.read().strip())
                except (OSError, ValueError):       # not there yet, or written half way
                    return None
            end = time.time() + 90                  # a run (7 s) is longer than two ticks (3 s); room for a loaded machine
            while time.time() < end and any(val(f"{n}.e") is None for n in "ab"):
                time.sleep(0.2)
            t = {k: val(k) for k in ("a.s", "a.e", "b.s", "b.e")}
            self.assertNotIn(None, t.values(), t)
            self.assertGreaterEqual(t["a.e"] - t["a.s"], 6)       # each run really lasted past a tick
            self.assertTrue(t["b.s"] >= t["a.e"] or t["a.s"] >= t["b.e"], t)      # one after the other, whichever went first
        finally:
            th.join(20)
            for k, v in saved.items():
                setattr(team, k, v)

    def run_replace(self, ver, ps, err="", free=(False, True)):
        """runner_replace with ps, kill and the lock faked; (killed pids, started count)"""
        import types
        d = tempfile.mkdtemp()
        lock = os.path.join(d, "runner.lock")
        if ver is not None:
            open(lock + ".ver", "w").write(ver)
        killed, started, seq = [], [], list(free)
        saved = (team.code_error, team.code_sig, team.subprocess, team.os.kill, team.time, os.environ.get("HIVEMUX_NO_RUNNER"))
        os.environ.pop("HIVEMUX_NO_RUNNER", None)
        team.code_error, team.code_sig = lambda: err, lambda: "new"
        team.subprocess = types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(stdout=ps))
        team.os.kill = lambda pid, sig: killed.append(pid)
        team.time = type("T", (), {"time": staticmethod(time.time), "strftime": staticmethod(time.strftime), "sleep": staticmethod(lambda n: None)})
        try:
            team.runner_replace(lock, "watch-loop", "/p", lambda: seq.pop(0) if len(seq) > 1 else seq[0], lambda: started.append(1))
        finally:
            team.code_error, team.code_sig, team.subprocess, team.os.kill, team.time = saved[:5]
            os.environ["HIVEMUX_NO_RUNNER"] = saved[5] or "1"
        return killed, started

    @property
    def PS(self):
        return (f"  123     1 /usr/bin/python3 {team.STABLE} watch-loop /p\n"
                f"  456     1 /usr/bin/python3 {team.STABLE} watch-loop /other\n")

    def test_s1_a_live_runner_without_a_stamp_is_replaced(self):
        self.assertEqual(self.run_replace(None, self.PS), ([123], [1]))

    def test_u1_a_stamped_runner_is_left_to_reload_itself(self):
        for ver in ("old", "new"):
            self.assertEqual(self.run_replace(ver, self.PS), ([], []))

    def test_u1_a_runner_with_a_run_in_flight_is_not_ended(self):
        self.assertEqual(self.run_replace(None, self.PS + "  900   123 sleep 100\n"), ([], []))

    def test_u2_only_this_installs_runner_is_ended(self):
        ps = ("  1     1 /usr/bin/python3 /other/install/bin/hivemux-team watch-loop /p\n"
              "  2     1 grep watch-loop /p\n"
              "  3     1 /usr/bin/python3 /somewhere/else.py x watch-loop /p\n")
        self.assertEqual(self.run_replace(None, ps), ([], []))

    def test_u3_new_code_that_compiles_but_does_not_import_is_not_switched(self):
        d = tempfile.mkdtemp()
        open(os.path.join(d, "hivemux-team"), "w").write("import no_such_module_xyz\n")
        saved = team.STABLE
        team.STABLE = os.path.join(d, "hivemux-team")
        try:
            self.assertIn("no_such_module_xyz", team.code_error())
        finally:
            team.STABLE = saved
        self.assertEqual(team.code_error(), "")

    def test_s4_new_code_that_does_not_compile_keeps_the_old_runner(self):
        self.assertEqual(self.run_replace("old", self.PS, err="SyntaxError('x')"), ([], []))

    def test_no_runner_is_started_fresh(self):
        self.assertEqual(self.run_replace(None, "", free=(True,)), ([], [1]))

    def test_s2_a_brew_keg_path_is_taken_by_its_opt_link(self):
        d = tempfile.mkdtemp()
        keg = os.path.join(d, "Cellar", "hivemux", "1.2", "libexec", "bin")
        opt = os.path.join(d, "opt", "hivemux", "libexec", "bin")
        os.makedirs(keg)
        os.makedirs(opt)
        open(os.path.join(opt, "hivemux-team"), "w").close()
        me = team.__file__
        team.__file__ = os.path.join(keg, "hivemux-team")
        try:
            self.assertEqual(team.stable_path(), os.path.join(opt, "hivemux-team"))
        finally:
            team.__file__ = me

    def test_s5_waits_loop_reloads_the_same_way(self):
        self.assertIn('runner_reload(sig, ["waits-loop"', open(team.__file__).read())

    def test_watch_runner_is_off_under_tests(self):
        self.assertTrue(os.environ.get("HIVEMUX_NO_RUNNER"))


if __name__ == "__main__":
    unittest.main()
