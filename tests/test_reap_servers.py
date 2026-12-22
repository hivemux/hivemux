"""Servers a Claude started and left: stopped once no Claude is where it was started and the server has rested."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, json, os, shutil, socket, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REAP = os.path.join(HERE, "..", "bin", "hivemux-reap")


def load():
    l = importlib.machinery.SourceFileLoader("hivemux_reap_s", REAP)
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_reap_s", l))
    l.exec_module(m)
    return m


class KeepAmbiguous(unittest.TestCase):
    def test_a_number_that_is_a_pid_and_a_port_of_another_is_refused(self):
        m = load()
        m.cputimes = lambda: {5173: (0, "x"), 900: (0, "y")}
        m.sockets = lambda: ({900: {"5173"}}, {})
        added = []
        m.hivemux_ledger.keep_add = lambda *a: added.append(a)
        self.assertEqual(m.keep_cmd(["5173"]), 1)
        self.assertEqual(added, [])
        self.assertEqual(m.keep_cmd(["900"]), 0)


class Judge(unittest.TestCase):
    def setUp(self):
        self.m = load()

    def row(self, cpu=10.0, inbound=0, there=False):
        return [{"key": "1:1", "cpu": cpu, "inbound": inbound, "there": there}]

    def test_first_look_only_starts_the_clock(self):
        keep, stop, _ = self.m.judge_servers(self.row(), {}, 1000, idle=60)
        self.assertEqual(stop, [])
        self.assertEqual(keep["1:1"]["absent"], 1000)

    def test_gone_and_resting_long_enough_is_stopped(self):
        keep, _, _ = self.m.judge_servers(self.row(), {}, 1000, idle=60)
        _, stop, _ = self.m.judge_servers(self.row(cpu=10.2), keep, 1061, idle=60)
        self.assertEqual(stop, ["1:1"])

    def test_cpu_or_a_connection_is_work(self):
        keep, _, _ = self.m.judge_servers(self.row(), {}, 1000, idle=60)
        keep, stop, _ = self.m.judge_servers(self.row(cpu=20.0), keep, 1061, idle=60)
        self.assertEqual(stop, [])
        keep, stop, _ = self.m.judge_servers(self.row(cpu=20.0, inbound=1), keep, 1200, idle=60)
        self.assertEqual(stop, [])

    def test_a_claude_seen_there_starts_over(self):
        keep, _, _ = self.m.judge_servers(self.row(), {}, 1000, idle=60)
        keep, _, _ = self.m.judge_servers(self.row(there=True), keep, 1030, idle=60)
        self.assertIsNone(keep["1:1"]["absent"])
        keep, stop, _ = self.m.judge_servers(self.row(), keep, 1070, idle=60)
        self.assertEqual(stop, [])                      # gone only 0s by this look

    def test_a_claude_still_there_is_told_once_per_rest(self):
        keep, _, tell = self.m.judge_servers(self.row(there=True), {}, 1000, idle=60)
        self.assertEqual(tell, [])
        keep, stop, tell = self.m.judge_servers(self.row(there=True), keep, 1061, idle=60)
        self.assertEqual((stop, tell), ([], ["1:1"]))
        keep["1:1"]["told"] = 1061
        keep, _, tell = self.m.judge_servers(self.row(there=True), keep, 1200, idle=60)
        self.assertEqual(tell, [])                      # told already
        keep, _, tell = self.m.judge_servers(self.row(cpu=30.0, there=True), keep, 1300, idle=60)
        self.assertIsNone(keep["1:1"]["told"])          # it worked again: a new rest may be told


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Live(unittest.TestCase):
    """Real servers this test starts, named in HIVEMUX_REAP_ONLY; tmux is a stand-in"""

    def serve(self, pane, claude="999999"):
        port = free_port()
        env = dict(os.environ, TMUX_PANE=pane, TMUX="/tmp/x,100,0", CLAUDE_PID=claude)
        p = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], env=env, cwd=self.data,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.procs.append(p)
        for _ in range(50):
            with socket.socket() as c:
                if c.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.1)
        return p, port

    def reap(self, *a):
        env = dict(os.environ, XDG_DATA_HOME=self.data, HIVEMUX_REAP_FAKE="100 %3 %4 %9", HIVEMUX_SERVER_IDLE="0",
                   HIVEMUX_REAP_ONLY=",".join(str(p.pid) for p in self.procs), HIVEMUX_REAP_TELL_LOG=self.tell_log,
                   HIVEMUX_REAP_FAKE_PANES=json.dumps({"%3": ["dev", "claude"], "%4": ["⭐ lead", "zsh"], "%9": ["qa", "zsh"]}))
        return subprocess.run([sys.executable, REAP, "servers", *a], env=env, capture_output=True, text=True, timeout=60)

    def setUp(self):
        self.data, self.procs = tempfile.mkdtemp(), []
        self.tell_log = os.path.join(self.data, "told")
        open(self.tell_log, "w").close()

    def tearDown(self):
        for p in self.procs:
            p.kill()
        shutil.rmtree(self.data, ignore_errors=True)

    def test_only_the_left_one_is_stopped(self):
        left, _ = self.serve("%9")                     # no Claude in its pane now, its Claude is gone
        there, _ = self.serve("%3")                    # a Claude runs in its pane
        lead, _ = self.serve("%4")                     # the lead's: others use it
        noted, port = self.serve("%9")
        portonly, port2 = self.serve("%3")             # its port is written in a note, not its pid: no shield
        os.makedirs(os.path.join(self.data, "hivemux", "handoff"))
        open(os.path.join(self.data, "hivemux", "handoff", "s.notes.md"), "w").write(f"- vite kept, pid {noted.pid}; also :{port2}\n")
        r = self.reap()
        self.assertIn(str(left.pid), r.stdout, r.stderr)
        self.assertIsNone(left.poll())                  # a list ends nothing
        self.reap("--apply")
        left.wait(timeout=15)
        for p in (there, lead, noted, portonly):
            self.assertIsNone(p.poll())
        told = open(self.tell_log).read()
        self.assertIn(f"%3\t[hivemux] A server you started has been idle 0 min: pid {there.pid}", told)
        self.assertIn(f"%3\t[hivemux] A server you started has been idle 0 min: pid {portonly.pid}", told)
        self.assertIn(f"hivemux keep {there.pid}", told)
        self.assertEqual(told.count("\n"), 2)           # not the lead's, not the one whose pid is noted
        self.reap("--apply")
        self.assertEqual(open(self.tell_log).read().count("\n"), 2)   # once

    def test_ps_names_the_owner_and_changes_nothing(self):
        there, port = self.serve("%3")
        left, _ = self.serve("%9")
        env = dict(os.environ, XDG_DATA_HOME=self.data, HIVEMUX_REAP_FAKE="100 %3 %4 %9", HIVEMUX_REAP_ONLY=",".join(str(p.pid) for p in self.procs),
                   HIVEMUX_REAP_FAKE_PANES=json.dumps({"%3": ["dev", "claude"], "%9": ["qa", "zsh"]}))
        r = subprocess.run([sys.executable, REAP, "ps", "--json"], env=env, capture_output=True, text=True, timeout=60)
        rows = {x["pid"]: x for x in json.loads(r.stdout)}
        self.assertEqual((rows[there.pid]["role"], rows[there.pid]["ports"], rows[there.pid]["claude_there"]), ("dev", [str(port)], True), r.stderr)
        self.assertEqual((rows[left.pid]["role"], rows[left.pid]["claude_there"], rows[left.pid]["starter_alive"]), ("qa", False, False))
        self.assertFalse(rows[left.pid]["kept"])
        self.assertIn("team", rows[left.pid])
        r = subprocess.run([sys.executable, REAP, "ps", "--mine"], env=dict(env, TMUX_PANE=""), capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)                # pane unknown: loud, not an empty list
        self.assertIn("pane unknown", r.stderr)
        r = subprocess.run([sys.executable, REAP, "ps"], env=env, capture_output=True, text=True, timeout=60)
        self.assertIn(str(left.pid), r.stdout)
        self.assertIsNone(left.poll())

    def test_nothing_is_done_when_tmux_does_not_answer(self):
        left, _ = self.serve("%9")
        env = dict(os.environ, XDG_DATA_HOME=self.data, HIVEMUX_REAP_FAKE="", HIVEMUX_SERVER_IDLE="0", HIVEMUX_REAP_ONLY=str(left.pid))
        r = subprocess.run([sys.executable, REAP, "servers", "--apply"], env=env, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIsNone(left.poll())


class Noted(unittest.TestCase):
    """Only a pid in a note keeps a server; a port in a note shields nothing"""

    def setUp(self):
        self.m = load()
        self.tmp = tempfile.mkdtemp()
        self.m.DATA = os.path.join(self.tmp, "data")
        self.a = os.path.join(self.tmp, "a")
        os.makedirs(os.path.join(self.a, ".hivemux", "notes"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_port_in_a_note_does_not_count_a_pid_does(self):
        open(os.path.join(self.a, ".hivemux", "notes", "dev.md"), "w").write("dev server on :3000, pid 222 kept\n")
        self.assertEqual(self.m.noted(111, {self.a}), "")
        self.assertEqual(self.m.noted(222, {self.a}), "dev.md")


if __name__ == "__main__":
    unittest.main()
