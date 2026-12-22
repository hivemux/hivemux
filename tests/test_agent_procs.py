"""The keep record, the subagent process ledger and the stop at a subagent's end (bin/hivemux-reap, bin/hivemux_ledger.py)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json, os, shutil, socket, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REAP = os.path.join(HERE, "..", "bin", "hivemux-reap")
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
import hivemux_ledger


def _alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()[:1] not in ("", "Z")


def _try_kill(pid):
    try:
        os.kill(pid, 9)
    except OSError:
        pass


def _wait_dead(pid, timeout):
    end = time.time() + (timeout or 10)
    while time.time() < end:
        if not _alive(pid):
            return
        time.sleep(0.1)
    raise subprocess.TimeoutExpired("wait", timeout)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Ledger(unittest.TestCase):
    def setUp(self):
        self.data, self.procs, self.servers = tempfile.mkdtemp(), [], []
        self.addCleanup(shutil.rmtree, self.data, True)
        self.addCleanup(lambda: [p.kill() for p in self.procs] + [_try_kill(x.pid) for x in self.servers])
        self.env = dict(os.environ, XDG_DATA_HOME=self.data, HIVEMUX_REAP_FAKE="100 %9", HIVEMUX_AGENT_IDLE="0", HIVEMUX_AGENT_STOP="1",
                        HIVEMUX_REAP_TELL_LOG=os.path.join(self.data, "told"), HIVEMUX_REAP_FAKE_PANES=json.dumps({"%9": ["dev", "claude"]}))
        open(self.env["HIVEMUX_REAP_TELL_LOG"], "w").close()
        os.environ["XDG_DATA_HOME"] = self.data
        self.addCleanup(lambda: os.environ.pop("XDG_DATA_HOME", None))
        self.tdir = os.path.join(self.data, "proj")
        os.makedirs(os.path.join(self.tdir, "s1", "subagents"))
        self.transcript = os.path.join(self.tdir, "s1.jsonl")
        open(self.transcript, "w").close()

    def serve(self, claude=None):
        """A server below its own Bash shell, a child of this test process (standing in for Claude): .pid is the server's, .cmd the shell's command"""
        port = free_port()
        cmd = f"python3 -m http.server {port} --bind 127.0.0.1 & wait"
        env = dict(os.environ, TMUX_PANE="%9", TMUX="/tmp/x,100,0", CLAUDE_PID=str(os.getpid()))
        sh = subprocess.Popen(["sh", "-c", cmd], env=env, cwd=self.data, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.procs.append(sh)
        for _ in range(50):
            with socket.socket() as c:
                if c.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.1)
        kids = subprocess.run(["pgrep", "-P", str(sh.pid)], capture_output=True, text=True).stdout.split()
        srv = type("Srv", (), {})()
        srv.pid, srv.cmd, srv.shell = int(kids[0]), cmd, sh
        srv.poll = lambda: None if _alive(srv.pid) else 1
        srv.kill = lambda: (sh.kill(), os.kill(srv.pid, 9))
        srv.wait = lambda timeout=None: _wait_dead(srv.pid, timeout)
        self.servers.append(srv)
        return srv, port

    def reap(self, *a):
        env = dict(self.env, HIVEMUX_REAP_ONLY=",".join(str(x.pid) for x in self.servers))
        return subprocess.run([sys.executable, REAP, *a], env=env, capture_output=True, text=True, timeout=60)

    def stamp(self, agent, srv, claude=None):
        return self.reap("stamp", claude or str(os.getpid()), agent, self.transcript, str(int(time.time()) - 30), srv.cmd)

    def finish(self, agent):
        with open(os.path.join(self.tdir, "s1", "subagents", f"agent-{agent}.meta.json"), "w") as f:
            json.dump({"finished": True}, f)

    def test_a_subagent_start_gets_a_row_with_its_agent_id(self):
        p, port = self.serve()
        self.stamp("A1", p)
        rows = hivemux_ledger.ledger()
        self.assertEqual([(r["pid"], r["agent"], r["claude"]) for r in rows], [(p.pid, "A1", os.getpid())])

    def test_another_claudes_or_another_shells_process_gets_no_row(self):
        p, port = self.serve()
        q, _ = self.serve()
        self.stamp("A1", p, claude="888888")                  # shell is not below that Claude
        self.assertEqual(hivemux_ledger.ledger(), [])
        self.stamp("A1", type("C", (), {"cmd": "python3 -m http.server 1 & wait"})())   # no shell runs that command
        self.assertEqual(hivemux_ledger.ledger(), [])
        self.stamp("A1", p)                                   # only the shell that ran this command
        self.assertEqual([r["pid"] for r in hivemux_ledger.ledger()], [p.pid])

    def run_step(self):
        code = ("import importlib.machinery, importlib.util, sys; "
                "l = importlib.machinery.SourceFileLoader('r', %r); m = importlib.util.module_from_spec(importlib.util.spec_from_loader('r', l)); "
                "l.exec_module(m); sys.exit(m.agent_procs(True))" % os.path.abspath(REAP))
        env = dict(self.env, HIVEMUX_REAP_ONLY=",".join(str(x.pid) for x in self.servers))
        return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)

    def test_step_stops_only_an_ended_agents_process(self):
        p, port = self.serve()
        self.stamp("A1", p)
        self.run_step()
        self.assertIsNone(p.poll())                       # agent not finished
        self.finish("A1")
        r = self.run_step()
        p.wait(timeout=15)
        with open(os.path.join(self.data, "hivemux", "reap.log")) as f:
            self.assertIn(f"agent processes stopped: {p.pid}", f.read(), r.stderr)

    def test_off_by_default_nothing_is_stopped_or_told(self):
        p, port = self.serve()
        self.stamp("A1", p)
        self.finish("A1")
        self.env["HIVEMUX_AGENT_STOP"] = "0"
        self.run_step()
        self.assertIsNone(p.poll())
        self.assertEqual(open(self.env["HIVEMUX_REAP_TELL_LOG"]).read(), "")
        self.assertEqual(len(hivemux_ledger.ledger()), 1)          # the ledger still records

    def test_a_connected_one_is_told_not_stopped_and_a_kept_one_is_left(self):
        p, port = self.serve()
        k, kport = self.serve()
        self.stamp("A1", p)
        self.stamp("A1", k)
        start = subprocess.run(["ps", "-p", str(k.pid), "-o", "lstart="], capture_output=True, text=True).stdout
        self.finish("A1")
        c = socket.create_connection(("127.0.0.1", port))
        self.addCleanup(c.close)
        hivemux_ledger.keep_add(k.pid, " ".join(start.split()), "test")
        time.sleep(1)                                     # the server has taken the connection
        self.run_step()
        self.assertIsNone(p.poll())
        self.assertIsNone(k.poll())
        self.assertIn(f"pid {p.pid}", open(self.env["HIVEMUX_REAP_TELL_LOG"]).read())

    def test_l10_a_tree_with_a_kept_or_connected_child_is_not_ended(self):
        import importlib.machinery, importlib.util
        ld = importlib.machinery.SourceFileLoader("reap_tb", REAP)
        reap = importlib.util.module_from_spec(importlib.util.spec_from_loader("reap_tb", ld))
        ld.exec_module(reap)
        t = {1: {"cmd": "pnpm dev", "server": "s"}, 2: {"cmd": "node vite --port 5173", "server": "s"}}
        cpu = {1: (0, "st1"), 2: (0, "st2")}
        self.assertEqual(reap.tree_blocked(t, {1, 2}, 1, "s", cpu, {2: {"5173"}}, {"5173": 0}), "")            # control: idle, not kept
        self.assertIn("connected", reap.tree_blocked(t, {1, 2}, 1, "s", cpu, {2: {"5173"}}, {"5173": 1}))
        hivemux_ledger.keep_add(2, "st2", "test")
        self.assertIn("kept", reap.tree_blocked(t, {1, 2}, 1, "s", cpu, {}, {}))
        t[2]["cmd"] = "python3 runner.py"
        self.assertIn("no dev server", reap.tree_blocked(t, {1, 2}, 1, "s", {1: (0, "st1"), 2: (0, "other")}, {}, {}))

    def test_l6_prune_drops_rows_of_gone_processes_only(self):
        hivemux_ledger.ledger_add(11, "Mon Jan  1 00:00:01 2026", 11, "A1", self.transcript, 1)
        hivemux_ledger.ledger_add(12, "Mon Jan  1 00:00:02 2026", 12, "A1", self.transcript, 1)
        hivemux_ledger.keep_add(11, "Mon Jan  1 00:00:01 2026", "x")
        hivemux_ledger.keep_add(13, "Mon Jan  1 00:00:03 2026", "y")
        self.assertEqual(hivemux_ledger.prune({("12", "Mon Jan  1 00:00:02 2026"), ("11", "Mon Jan  1 00:00:99 2026")}), 3)
        self.assertEqual([r["pid"] for r in hivemux_ledger.ledger()], [12])        # a reused pid with another start is another process
        self.assertFalse(hivemux_ledger.kept(11, "Mon Jan  1 00:00:01 2026"))
        self.assertEqual(hivemux_ledger.prune({("12", "Mon Jan  1 00:00:02 2026")}), 0)

    def test_l6_prune_keeps_rows_written_after_the_snapshot(self):
        n = int(time.time())
        hivemux_ledger.ledger_add(21, "st21", 21, "A1", self.transcript, 1)
        hivemux_ledger.keep_add(22, "st22", "x")
        self.assertEqual(hivemux_ledger.prune(set(), time.time() - 5), 0)          # written after the snapshot: stays
        self.assertEqual(hivemux_ledger.prune(set(), n + 0.9), 0)                  # same second as the snapshot, a fraction later: stays
        self.assertEqual(hivemux_ledger.prune(set(), time.time() + 5), 2)          # older than the snapshot and not live: goes

    def test_l6_the_transcript_is_read_again_only_when_it_changed(self):
        with open(self.transcript, "w") as f:
            f.write("nothing\n")
        self.assertFalse(hivemux_ledger.agent_ended("A9", self.transcript))
        real, reads = open, []
        import builtins
        builtins.open = lambda path, *a, **k: reads.append(path) or real(path, *a, **k)
        try:
            self.assertFalse(hivemux_ledger.agent_ended("A9", self.transcript))
        finally:
            builtins.open = real
        self.assertNotIn(self.transcript, reads)
        time.sleep(0.01)
        with open(self.transcript, "w") as f:
            f.write("A9 <status>killed</status>\n")
        self.assertTrue(hivemux_ledger.agent_ended("A9", self.transcript))

    def test_keep_record_is_pid_plus_start(self):
        hivemux_ledger.keep_add(4242, "Mon Jan  1 00:00:00 2026", "why")
        self.assertTrue(hivemux_ledger.kept(4242, "Mon Jan  1 00:00:00 2026"))
        self.assertFalse(hivemux_ledger.kept(4242, "Tue Jan  2 00:00:00 2026"))   # a reused pid


class Unit(unittest.TestCase):
    """bin/hivemux-reap loaded in-process with a fake process table"""
    ST = "Tue Dec 22 12:00:00 2026"

    def setUp(self):
        import importlib.machinery, importlib.util
        self.data = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.data, True)
        old = {k: os.environ.get(k) for k in ("XDG_DATA_HOME", "HIVEMUX_AGENT_IDLE", "HIVEMUX_AGENT_STOP")}
        os.environ.update(XDG_DATA_HOME=self.data, HIVEMUX_AGENT_IDLE="0", HIVEMUX_AGENT_STOP="1")
        self.addCleanup(lambda: [os.environ.pop(k) if v is None else os.environ.__setitem__(k, v) for k, v in old.items()])
        l = importlib.machinery.SourceFileLoader("reap_unit", REAP)
        self.m = importlib.util.module_from_spec(importlib.util.spec_from_loader("reap_unit", l))
        l.exec_module(self.m)
        self.m.protected = lambda t: set()

    def test_a_process_of_the_main_session_is_not_stamped(self):
        m = self.m
        fake = {990001: {"ppid": 1, "age": 5, "rss": 1, "cmd": "node /x/node_modules/.bin/vite --port 5173", "pane": "%1", "server": "1", "claude": 500},
                990002: {"ppid": 1, "age": 5, "rss": 1, "cmd": "/usr/bin/python3 /opt/hivemux/bin/hivemux-team watch-loop /x", "pane": "", "server": "", "claude": 500}}
        m.table = lambda: dict(fake)
        m.cputimes = lambda: {p: (0.1, self.ST) for p in fake}
        self.assertEqual(m.stamp(500, "A1", "/x/s.jsonl", int(time.time()) - 60, "cd /x && cargo test 2>&1 | tail -5"), 0)
        self.assertEqual(hivemux_ledger.ledger(), [])

    def test_two_shells_with_the_same_command_in_the_window_ledger_nothing(self):
        m = self.m
        cmd = "npm run dev"
        fake = {10: {"ppid": 500, "age": 5, "rss": 1, "cmd": f"/bin/zsh -c eval {cmd}", "pane": "%1", "server": "1", "claude": 500},
                11: {"ppid": 500, "age": 4, "rss": 1, "cmd": f"/bin/zsh -c eval {cmd}", "pane": "%1", "server": "1", "claude": 500},
                12: {"ppid": 10, "age": 3, "rss": 1, "cmd": "node vite", "pane": "%1", "server": "1", "claude": 500},
                13: {"ppid": 11, "age": 3, "rss": 1, "cmd": "node vite", "pane": "%1", "server": "1", "claude": 500}}
        m.table = lambda: dict(fake)
        m.cputimes = lambda: {p: (0.1, self.ST) for p in fake}
        self.assertEqual(m.stamp(500, "A1", "/x/s.jsonl", int(time.time()) - 60, cmd), 0)
        self.assertEqual(hivemux_ledger.ledger(), [])
        del fake[11], fake[13]
        self.assertEqual(m.stamp(500, "A1", "/x/s.jsonl", int(time.time()) - 60, cmd), 1)   # one shell: its child is ledgered

    def test_a_kept_or_connected_child_keeps_the_whole_tree(self):
        m, L = self.m, hivemux_ledger
        for why in ("kept", "connected"):
            t = {991: {"ppid": 1, "age": 900, "rss": 1, "cmd": "pnpm dev", "pane": "%1", "server": "1", "claude": 500},
                 992: {"ppid": 991, "age": 900, "rss": 1, "cmd": "node /p/node_modules/.bin/vite", "pane": "%1", "server": "1", "claude": 500}}
            ended = []
            m.hivemux_ledger = type("L", (), {"ledger": staticmethod(lambda: [{"pid": 991, "start": self.ST, "pgid": 991, "agent": "A1", "transcript": "/x.jsonl", "claude": 500}]),
                                              "agent_ended": staticmethod(lambda a, tr: True),
                                              "kept": staticmethod(lambda pid, st: why == "kept" and pid == 992)})
            m.tmux_state = lambda: ("1", {"%1"})
            m.table = lambda: dict(t)
            m.cputimes = lambda: {p: (0.1, self.ST) for p in t}
            m.sockets = lambda: ({992: {"5173"}}, {"5173": 1 if why == "connected" else 0})
            m.pane_info = lambda: {}
            m.cwd_of = lambda pid: "/p"
            m.end = lambda pids, tt: ended.append(pids)
            m.agent_procs(True)
            self.assertEqual(ended, [], why)


if __name__ == "__main__":
    unittest.main()
