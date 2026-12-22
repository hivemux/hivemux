"""The keep record, the subagent process ledger and the stop at a subagent's end (bin/hivemux-reap, bin/hivemux_ledger.py)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json, os, shutil, socket, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REAP = os.path.join(HERE, "..", "bin", "hivemux-reap")
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
import hivemux_ledger


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Ledger(unittest.TestCase):
    def setUp(self):
        self.data, self.procs = tempfile.mkdtemp(), []
        self.addCleanup(shutil.rmtree, self.data, True)
        self.addCleanup(lambda: [p.kill() for p in self.procs])
        self.env = dict(os.environ, XDG_DATA_HOME=self.data, HIVEMUX_REAP_FAKE="100 %9", HIVEMUX_AGENT_IDLE="0", HIVEMUX_AGENT_STOP="1",
                        HIVEMUX_REAP_TELL_LOG=os.path.join(self.data, "told"), HIVEMUX_REAP_FAKE_PANES=json.dumps({"%9": ["dev", "claude"]}))
        open(self.env["HIVEMUX_REAP_TELL_LOG"], "w").close()
        os.environ["XDG_DATA_HOME"] = self.data
        self.addCleanup(lambda: os.environ.pop("XDG_DATA_HOME", None))
        self.tdir = os.path.join(self.data, "proj")
        os.makedirs(os.path.join(self.tdir, "s1", "subagents"))
        self.transcript = os.path.join(self.tdir, "s1.jsonl")
        open(self.transcript, "w").close()

    def serve(self, claude="777777"):
        port = free_port()
        env = dict(os.environ, TMUX_PANE="%9", TMUX="/tmp/x,100,0", CLAUDE_PID=claude)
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
        env = dict(self.env, HIVEMUX_REAP_ONLY=",".join(str(p.pid) for p in self.procs))
        return subprocess.run([sys.executable, REAP, *a], env=env, capture_output=True, text=True, timeout=60)

    def stamp(self, agent, cmd, claude="777777"):
        return self.reap("stamp", claude, agent, self.transcript, str(int(time.time()) - 30), cmd)

    def finish(self, agent):
        with open(os.path.join(self.tdir, "s1", "subagents", f"agent-{agent}.meta.json"), "w") as f:
            json.dump({"finished": True}, f)

    def test_a_subagent_start_gets_a_row_with_its_agent_id_other_claudes_none(self):
        p, port = self.serve()
        other, _ = self.serve(claude="888888")
        self.stamp("A1", f"nohup python3 -m http.server {port} &")
        rows = hivemux_ledger.ledger()
        self.assertEqual([(r["pid"], r["agent"], r["claude"]) for r in rows], [(p.pid, "A1", 777777)])

    def run_step(self):
        code = ("import importlib.machinery, importlib.util, sys; "
                "l = importlib.machinery.SourceFileLoader('r', %r); m = importlib.util.module_from_spec(importlib.util.spec_from_loader('r', l)); "
                "l.exec_module(m); sys.exit(m.agent_procs(True))" % os.path.abspath(REAP))
        env = dict(self.env, HIVEMUX_REAP_ONLY=",".join(str(p.pid) for p in self.procs))
        return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)

    def test_step_stops_only_an_ended_agents_process(self):
        p, port = self.serve()
        self.stamp("A1", f"nohup python3 -m http.server {port} &")
        self.run_step()
        self.assertIsNone(p.poll())                       # agent not finished
        self.finish("A1")
        r = self.run_step()
        p.wait(timeout=15)
        with open(os.path.join(self.data, "hivemux", "reap.log")) as f:
            self.assertIn(f"agent processes stopped: {p.pid}", f.read(), r.stderr)

    def test_off_by_default_nothing_is_stopped_or_told(self):
        p, port = self.serve()
        self.stamp("A1", f"nohup python3 -m http.server {port} &")
        self.finish("A1")
        self.env.pop("HIVEMUX_AGENT_STOP")
        self.run_step()
        self.assertIsNone(p.poll())
        self.assertEqual(open(self.env["HIVEMUX_REAP_TELL_LOG"]).read(), "")
        self.assertEqual(len(hivemux_ledger.ledger()), 1)          # the ledger still records

    def test_a_connected_one_is_told_not_stopped_and_a_kept_one_is_left(self):
        p, port = self.serve()
        k, kport = self.serve()
        self.stamp("A1", f"nohup python3 -m http.server {port} & python3 -m http.server {kport}")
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

    def test_keep_record_is_pid_plus_start(self):
        hivemux_ledger.keep_add(4242, "Mon Jan  1 00:00:00 2026", "why")
        self.assertTrue(hivemux_ledger.kept(4242, "Mon Jan  1 00:00:00 2026"))
        self.assertFalse(hivemux_ledger.kept(4242, "Tue Jan  2 00:00:00 2026"))   # a reused pid


if __name__ == "__main__":
    unittest.main()
