"""hivemux reap revive on a real tmux server: a Claude pane back at a bare shell gets one try (hivemux-resume), a pane
closed on purpose or clocked out is left, and a pane whose try is spent is not started again: the person gets a notice."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
SOCK = f"hmrv{os.getpid()}"
ENV = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_TMPDIR", "TMUX_PANE", "HIVEMUX_REAP_FAKE",
                                                         "HIVEMUX_NO_RESUME")}
FAKE_CLAUDE = """#!/bin/bash
echo "$TMUX_PANE" >> '{dir}/runs'
printf '\\033[?1049h'
exec sleep 60
"""


def tmux(*a):
    return subprocess.run(["tmux", "-f", "/dev/null", "-L", SOCK, *a], capture_output=True, text=True, timeout=20, env=ENV)


def load_reap():
    loader = importlib.machinery.SourceFileLoader("hivemux_reap_t", os.path.join(BIN, "hivemux-reap"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    m = importlib.util.module_from_spec(spec)
    loader.exec_module(m)
    return m


@unittest.skipUnless(shutil.which("tmux") and shutil.which("zsh"), "tmux or zsh missing")
class ReviveRealPane(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cwd = os.path.join(self.tmp, "proj")
        os.makedirs(self.cwd)
        r = tmux("new-session", "-d", "-s", "proj", "-x", "120", "-y", "30", "-c", self.cwd, "env", "PS1=%% ", "zsh", "-f")
        self.assertEqual(r.returncode, 0, r.stderr)
        tmux("set", "-t", "=proj:", "@hivemux-folder", self.cwd)
        self.panes = {}
        for name in ("dead", "closed", "offwork", "spent"):
            if name != "dead":
                tmux("new-window", "-t", "proj", "-c", self.cwd, "env", "PS1=%% ", "zsh", "-f")
            pane = tmux("display", "-p", "#{pane_id}").stdout.strip()
            tmux("rename-window", "-t", pane, name)
            tmux("set", "-w", "-t", pane, "automatic-rename", "off")
            tmux("set", "-p", "-t", pane, "@claude_session", f"sid-{name}")
            tmux("set", "-p", "-t", pane, "@claude_cwd", self.cwd)
            self.panes[name] = pane
        tmux("set", "-p", "-t", self.panes["closed"], "@claude_closed", "1")
        tmux("set", "-p", "-t", self.panes["offwork"], "@claude_offwork", "1")
        tmux("set", "-p", "-t", self.panes["spent"], "@hivemux-revive", str(int(time.time()) - 60))
        # state, not time: every pane shows its "%" prompt (zsh is up and reads keys) before the sweep types into one
        for _ in range(600):
            if all(tmux("capture-pane", "-p", "-t", p).stdout.strip().endswith("%") for p in self.panes.values()):
                break
            time.sleep(0.05)
        else:
            self.fail("the shells did not come up")
        claude = os.path.join(self.tmp, "hivemux-claude")
        with open(claude, "w") as f:
            f.write(FAKE_CLAUDE.format(dir=self.tmp))
        os.chmod(claude, 0o755)
        sock = tmux("display", "-p", "#{socket_path}").stdout.strip()
        self.env = {**ENV, "TMUX": f"{sock},0,0", "HOME": self.tmp, "XDG_DATA_HOME": self.tmp, "HIVEMUX_CLAUDE": claude,
                    "HIVEMUX_LANG": "en"}

    def diag(self):
        # tearDown removes the logs: a failing run shows what the sweep and the resume did and what the panes show
        out = []
        for n in ("reap.log", "resume.log"):
            try:
                with open(os.path.join(self.tmp, "hivemux", n)) as f:
                    out.append(f"--- {n}\n" + f.read())
            except OSError:
                out.append(f"--- {n} missing")
        for k, p in self.panes.items():
            out.append(f"--- pane {k} {p}\n" + tmux("capture-pane", "-p", "-t", p).stdout)
        ps = subprocess.run(["ps", "-U", str(os.getuid()), "-wwo", "pid=,ppid=,command="], capture_output=True, text=True).stdout
        out.append("--- hivemux processes\n" + "\n".join(l for l in ps.splitlines() if "hivemux" in l and "unittest" not in l))
        return "\n".join(out)

    def tearDown(self):
        tmux("kill-server")
        self.stop_resumes()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def stop_resumes(self):
        # the resume started by the sweep is in its own session and still waits on its pane: it goes with the test
        ps = subprocess.run(["ps", "-U", str(os.getuid()), "-wwo", "pid=,command="], capture_output=True, text=True).stdout
        for l in ps.splitlines():
            pid, _, cmd = l.strip().partition(" ")
            if self.tmp in cmd and "hivemux-resume" in cmd:
                try:
                    os.kill(int(pid), 15)
                except OSError:
                    pass
        time.sleep(0.3)

    def sweep(self, *a):
        return subprocess.run([os.path.join(BIN, "hivemux-reap"), "revive", *a], env=self.env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=60)

    def runs(self):
        p = os.path.join(self.tmp, "runs")
        if not os.path.exists(p):
            return []
        with open(p) as f:
            return f.read().split()

    def opt(self, pane, name):
        return tmux("show", "-pqv", "-t", pane, name).stdout.strip()

    def test_another_servers_resume_of_the_same_pane_id_is_not_work_on_this_pane(self):
        # every tmux server has a %0: a resume running for another server's %0 (another test run, another socket)
        # must not keep this pane from being revived
        other = subprocess.Popen(["bash", "-c", "sleep 60; true", "hivemux-resume", self.panes["dead"], "sid-other", "/elsewhere"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            r = self.sweep()
            self.assertEqual([l.split("\t")[0] for l in r.stdout.splitlines()], [self.panes["dead"]], r.stdout)
        finally:
            other.kill()
            other.wait()

    def test_dry_run_starts_nothing(self):
        r = self.sweep()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([l.split("\t")[0] for l in r.stdout.splitlines()], [self.panes["dead"]], r.stdout)
        time.sleep(1)
        self.assertEqual(self.runs(), [])
        self.assertEqual(self.opt(self.panes["dead"], "@hivemux-revive"), "")

    def test_dead_revived_once_others_left(self):
        # a second session in the same folder, its Claude up: it must not clear the first one's notice
        tmux("new-session", "-d", "-s", "proj2", "-c", self.cwd, "cat")
        tmux("set", "-t", "=proj2:", "@hivemux-folder", self.cwd)
        tmux("set", "-p", "-t", "=proj2:", "@claude_session", "sid-other")
        r = self.sweep("--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        for _ in range(600):              # up to 60 s: a resume starts slowly on a loaded Mac (qa saw 10 s fail at load 15)
            if self.runs():
                break
            time.sleep(0.1)
        self.assertEqual(self.runs(), [self.panes["dead"]], self.diag())
        self.assertTrue(self.opt(self.panes["dead"], "@hivemux-revive").isdigit())
        with open(os.path.join(self.tmp, "hivemux", "reap.log")) as f:
            reap_log = f.read()
        self.assertIn(f"revive {self.panes['dead']}", reap_log)
        # the spent one: not started, the person told once
        self.assertEqual(self.opt(self.panes["spent"], "@hivemux-revive").split()[1:], ["told"])
        with open(os.path.join(self.tmp, "hivemux", "notices", "revive.json")) as f:
            notice = json.load(f)
        text = next(iter(notice.values()))["text"]
        self.assertIn("spent", text)
        self.assertNotIn("dead", text)
        # a second sweep: the revived Claude is up; nothing starts again
        for _ in range(50):
            if tmux("display", "-p", "-t", self.panes["dead"], "#{alternate_on}").stdout.strip() == "1":
                break
            time.sleep(0.1)
        self.sweep("--apply")
        time.sleep(1.5)
        self.assertEqual(self.runs(), [self.panes["dead"]])

    def flags(self, pane):
        return tmux("display", "-p", "-t", pane, "#{alternate_on}#{mouse_any_flag}#{mouse_sgr_flag}").stdout.strip()

    def wait_runs(self, n):
        for _ in range(600):
            if len(self.runs()) >= n:
                break
            time.sleep(0.1)

    def test_bare_shell_loses_mouse_and_alternate_screen(self):
        # 12-19: a dead Claude left mouse_any/sgr + alternate screen on, every mouse move typed junk at the prompt
        for name in ("closed", "offwork", "spent"):
            tmux("send-keys", "-t", self.panes[name], "printf '\\033[?1049h\\033[?1003h\\033[?1006h'", "Enter")
        time.sleep(0.6)
        self.assertEqual(self.flags(self.panes["closed"]), "111")
        self.sweep("--apply")
        time.sleep(0.5)
        for name in ("closed", "offwork", "spent"):
            self.assertEqual(self.flags(self.panes[name]), "000", name)

    def test_failed_try_is_tried_again_after_a_wait_then_after_a_longer_one(self):
        pane = self.panes["spent"]
        tmux("set", "-p", "-t", pane, "@hivemux-revive", f"{int(time.time()) - 700} told")
        self.sweep("--apply")
        self.wait_runs(2)
        self.assertIn(pane, self.runs())                       # the second try, 10 min after the first
        self.assertRegex(self.opt(pane, "@hivemux-revive"), r"^\d+ told n2$")
        tmux("set", "-p", "-t", pane, "@hivemux-revive", f"{int(time.time()) - 700} told n2")
        before = len(self.runs())
        self.sweep("--apply")
        time.sleep(1.5)
        self.assertEqual(len(self.runs()), before)             # the third wait is an hour
        tmux("set", "-p", "-t", pane, "@hivemux-revive", f"{int(time.time()) - 3700} told n3")
        before = len(self.runs())
        self.sweep("--apply")
        time.sleep(1.5)
        self.assertEqual(len(self.runs()), before)             # three tries: it gives up

    def test_error_of_a_failed_try_and_the_give_up_reach_reap_log(self):
        pane = self.panes["spent"]
        os.makedirs(os.path.join(self.tmp, "hivemux"), exist_ok=True)
        with open(os.path.join(self.tmp, "hivemux", "resume.log"), "w") as f:
            f.write(f"2026-12-21 16:00:00 fail {pane}: Claude did not stay up (sid-spent): No conversation found\n")
        tmux("set", "-p", "-t", pane, "@hivemux-revive", f"{int(time.time()) - 700} told")
        self.sweep("--apply")
        self.wait_runs(1)
        self.stop_resumes()
        tmux("send-keys", "-t", pane, "C-c")        # the fake Claude (sleep) ends: the pane is at its shell again
        for _ in range(100):
            if tmux("display", "-p", "-t", pane, "#{pane_current_command}").stdout.strip() in ("zsh", "-zsh"):
                break
            time.sleep(0.1)
        tmux("set", "-p", "-t", pane, "@hivemux-revive", f"{int(time.time()) - 3700} told n3")
        self.sweep("--apply")
        with open(os.path.join(self.tmp, "hivemux", "reap.log")) as f:
            log = f.read()
        self.assertIn("the last one said: Claude did not stay up (sid-spent): No conversation found", log)
        self.assertIn("gave up after 3 tries", log, self.diag())
        self.assertTrue(self.opt(pane, "@hivemux-revive").endswith("gaveup"))
        self.sweep("--apply")
        with open(os.path.join(self.tmp, "hivemux", "reap.log")) as f:
            self.assertEqual(f.read().count("gave up after"), 1)

    def test_worktree_sweep_skips_a_folder_that_is_not_git(self):
        r = subprocess.run([os.path.join(BIN, "hivemux-reap"), "worktrees"], env=self.env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=60)
        self.assertNotIn(self.cwd, r.stdout + r.stderr)

    def test_many_dead_all_revived_in_one_sweep(self):
        # 12-19 20:00: 48 Claudes killed at once came back 3 per 5-minute sweep (over an hour)
        for i in range(4):
            tmux("new-window", "-t", "proj", "-c", self.cwd, "env", "PS1=%% ", "zsh", "-f")
            pane = tmux("display", "-p", "#{pane_id}").stdout.strip()
            tmux("set", "-p", "-t", pane, "@claude_session", f"sid-more{i}")
            tmux("set", "-p", "-t", pane, "@claude_cwd", self.cwd)
        time.sleep(0.5)
        r = self.sweep("--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(r.stdout.splitlines()), 5, r.stdout)
        for _ in range(600):
            if len(self.runs()) >= 5:
                break
            time.sleep(0.1)
        self.assertEqual(len(set(self.runs())), 5)


class DeadRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reap = load_reap()

    def row(self, **kw):
        p = {f: "" for f in self.reap.FIELDS}
        p.update({"pane_id": "%5", "pane_pid": "100", "pane_current_command": "zsh", "@claude_session": "s"})
        p.update(kw)
        return p

    def test_rules(self):
        dead, now = self.reap.dead, str(int(time.time()))
        self.assertEqual(dead(self.row(), {}, set()), "")
        self.assertEqual(dead(self.row(**{"@claude_session": ""}), {}, set()), "no claude")
        self.assertEqual(dead(self.row(**{"@claude_session": "", "@hivemux-role": "qa"}), {}, set()), "")
        self.assertEqual(dead(self.row(pane_current_command="claude"), {}, set()), "up")
        self.assertEqual(dead(self.row(pane_current_command="-zsh"), {}, set()), "")
        self.assertEqual(dead(self.row(), {7: {"ppid": 100, "cmd": "bash x"}}, set()), "shell busy")
        self.assertEqual(dead(self.row(**{"@claude_closed": "1"}), {}, set()), "closed on purpose")
        self.assertEqual(dead(self.row(), {}, {"%5"}), "clocked out")
        self.assertEqual(dead(self.row(**{"@hivemux-role": "qa", "@hivemux-role-at": now}), {}, set()), "starting")
        busy = {7: {"ppid": 1, "cmd": "bash /x/bin/hivemux-resume %5 sid /p"}}
        self.assertEqual(dead(self.row(), busy, set()), "hivemux at work")
        other = {7: {"ppid": 1, "cmd": "bash /x/bin/hivemux-resume %50 sid /p"}}
        self.assertEqual(dead(self.row(), other, set()), "")


if __name__ == "__main__":
    unittest.main()
