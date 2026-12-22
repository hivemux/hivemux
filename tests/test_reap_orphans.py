import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, shutil, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REAP = os.path.join(HERE, "..", "bin", "hivemux-reap")


def load():
    l = importlib.machinery.SourceFileLoader("hivemux_reap_t", REAP)
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(l.name, l))
    l.exec_module(m)
    return m


def P(cmd, pane="", server="", ppid=1, age=7200, rss=1000):
    return {"ppid": ppid, "age": age, "rss": rss, "cmd": cmd, "pane": pane, "server": server}


class Classify(unittest.TestCase):
    """Pure: nothing here touches a real process / 순수: 진짜 프로세스는 건드리지 않는다"""

    def setUp(self):
        self.m = load()

    def test_kinds(self):
        k = self.m.kind_of
        self.assertEqual(k("node /x/node_modules/.bin/vite dev --port 5173"), "dev")
        self.assertEqual(k("/Users/e/.cache/node/corepack/v1/pnpm/12/pnpm-native exec wrangler dev"), "dev")
        self.assertEqual(k("/Users/e/.cache/ms-playwright/webkit-2272/Playwright"), "dev")
        self.assertEqual(k("/Users/e/.local/share/hivemux/sdk/venv/bin/python /x/hivemux-sdk --resume a"), "sdk")
        self.assertEqual(k("claude --resume abc -n x"), "claude")
        self.assertEqual(k("node /x/bin/peer-claude -n a"), "claude")
        self.assertEqual(k("-zsh"), "shell")
        for leave in ("/opt/homebrew/bin/tmux new-session -d -s 0", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                      "vim notes.txt", "python3 train.py", "/usr/bin/ssh host", "git status"):
            self.assertEqual(k(leave), "", leave)

    def test_ownership(self):
        t = {10: P("node vite dev", pane="%3", server="100"),                    # its pane is alive
             11: P("node vite dev", pane="%9", server="100"),                    # its pane is closed
             12: P("node vite dev", pane="%3", server="55"),                     # an earlier server
             13: P("node vite dev"),                                              # no tag: not ours to judge
             14: P("vim x", pane="%9", server="100"),                             # a kind to leave
             15: P("claude --resume z", pane="%9", server="100")}                 # a Claude of a closed pane
        got = {pid: (k, why) for pid, k, why in self.m.orphans(t, "100", {"%3"})}
        self.assertEqual(sorted(got), [11, 12, 15])
        self.assertEqual(got[12][0], "dev")
        self.assertEqual(got[15][0], "claude")

    def test_second_live_server_is_not_an_earlier_one(self):
        t = {12: P("node vite dev", pane="%3", server="55"), 13: P("node vite dev", pane="%3", server="56")}
        self.m._ALIVE.update({"55": True, "56": False})
        self.assertEqual([p for p, _, _ in self.m.orphans(t, "100", {"%3"})], [13])

    def test_only_one_pane_when_it_just_closed(self):
        t = {1: P("node vite dev", pane="%9", server="100"), 2: P("node vite dev", pane="%8", server="100")}
        self.assertEqual([p for p, _, _ in self.m.orphans(t, "100", {"%3"}, only_pane="%9")], [1])

    def test_never_ends_itself_or_its_parents(self):
        me = os.getpid()
        t = {me: P("node vite dev", pane="%9", server="55", ppid=me + 1), me + 1: P("zsh", pane="%9", server="55", ppid=1)}
        self.assertEqual(self.m.orphans(t, "100", {"%3"}), [])


@unittest.skipUnless(sys.platform == "darwin", "stand-in processes need macOS (codesign, process environment)")
class Live(unittest.TestCase):
    """Real processes, but only the ones this test starts: HIVEMUX_REAP_ONLY names them, and the stand-in server is refused
    without it. A fake server number must never be able to reach the processes of the machine the suite runs on.
    진짜 프로세스지만 이 시험이 띄운 것만: HIVEMUX_REAP_ONLY 가 그것들을 지정하고, 그것이 없으면 대역 서버는 받아들여지지 않는다."""

    def spawn(self, pane, server):
        env = dict(os.environ, TMUX_PANE=pane, TMUX="/tmp/x,%s,0" % server)
        return self.stand_in(env)

    def stand_in(self, env):
        # a copy of `sleep`: the environment of a system binary cannot be read (SIP), and the reaper rightly leaves those alone
        # `sleep` 의 사본: 시스템 바이너리의 환경은 읽을 수 없고 (SIP), 정리 도구는 그런 것을 두는 것이 맞다
        copy = os.path.join(self.data, "sleeper")
        if not os.path.exists(copy):
            shutil.copy("/bin/sleep", copy)
            subprocess.run(["codesign", "--force", "-s", "-", copy], capture_output=True)      # a copy must be signed again to run / 사본은 다시 서명해야 돈다
        return subprocess.Popen(["bash", "-c", 'exec -a "node /x/node_modules/.bin/vite dev" "$0" 60', copy], env=env)

    def run_reap(self, *args, fake="100 %3", only=True):
        env = dict(os.environ, XDG_DATA_HOME=self.data)
        if fake is not None:
            env["HIVEMUX_REAP_FAKE"] = fake
        if only:
            env["HIVEMUX_REAP_ONLY"] = ",".join(str(p.pid) for p in self.procs)
        return subprocess.run([sys.executable, REAP, *args], env=env, capture_output=True, text=True, timeout=60)

    def setUp(self):
        self.data = tempfile.mkdtemp()
        self.victim, self.keeper = self.spawn("%9", "55"), self.spawn("%3", "100")
        self.untagged = self.stand_in({k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE")})
        self.procs = [self.victim, self.keeper, self.untagged]
        time.sleep(0.5)

    def tearDown(self):
        for p in self.procs:
            p.kill()

    def test_a_list_does_not_end_anything_and_apply_waits_out_the_grace(self):
        r = self.run_reap("sweep")
        self.assertIn(str(self.victim.pid), r.stdout)
        self.assertIsNone(self.victim.poll())
        self.run_reap("sweep", "--apply")                        # the grace: just seen, not yet ended
        self.assertIsNone(self.victim.poll())

    def test_apply_ends_only_the_ownerless_one(self):
        self.run_reap("sweep", "--apply", "--grace", "0")
        self.victim.wait(timeout=15)
        self.assertIsNotNone(self.victim.poll())
        self.assertIsNone(self.keeper.poll())                    # its pane is alive
        self.assertIsNone(self.untagged.poll())                  # no tag

    def test_a_closed_pane_ends_what_it_started_at_once(self):
        closed = self.spawn("%9", "100")                        # started in this server's pane %9, which has just closed
        self.procs.append(closed)
        time.sleep(0.3)
        self.run_reap("pane", "%9")
        closed.wait(timeout=15)
        self.assertIsNone(self.keeper.poll())                    # another pane's
        self.assertIsNone(self.victim.poll())                    # an earlier server's: the sweep's, not this pane's

    def test_nothing_is_done_when_tmux_does_not_answer(self):
        r = self.run_reap("sweep", "--apply", "--grace", "0", fake="")
        self.assertNotEqual(r.returncode, 0)
        self.assertIsNone(self.victim.poll())

    def test_a_stand_in_server_without_the_pid_list_is_refused(self):
        r = self.run_reap("sweep", "--apply", "--grace", "0", only=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIsNone(self.victim.poll())


if __name__ == "__main__":
    unittest.main()
