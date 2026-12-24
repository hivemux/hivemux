import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import shutil
import os
import subprocess
import time
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envprobe  # noqa: E402
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "hivemux-worktree")
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", "HIVEMUX_LANG": "en", "CLAUDE_PID": "999999"}


def sh(*a, cwd=None):
    return subprocess.run(a, cwd=cwd, env=ENV, capture_output=True, text=True)


def probe(pid=None):
    """what lsof says about listeners, for a failure message (a CI runner's lsof differs from a Mac's)"""
    a = subprocess.run(["lsof", "-nP", "-iTCP", "-sTCP:LISTEN"], capture_output=True, text=True)
    b = subprocess.run(["lsof", "-nP", "-p", str(pid)], capture_output=True, text=True) if pid else None
    return "\nlisteners rc=%s: %s %s\nby pid: %s" % (a.returncode, a.stdout[-600:], a.stderr[-200:], (b.stdout[-600:] + b.stderr[-200:]) if b else "")


def done(path):
    return sh(sys.executable, BIN, "done", path, cwd="/")


@unittest.skipUnless(envprobe.lsof(), "this environment cannot list the processes (lsof), which done needs to tell what is in use")
class WorktreeDone(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.remote, self.repo = os.path.join(self.d, "r.git"), os.path.join(self.d, "repo")
        sh("git", "init", "-q", "--bare", self.remote)
        sh("git", "clone", "-q", self.remote, self.repo)
        sh("git", "-C", self.repo, "checkout", "-q", "-b", "main")
        open(os.path.join(self.repo, "a"), "w").write("1")
        sh("git", "-C", self.repo, "add", "a")
        sh("git", "-C", self.repo, "commit", "-qm", "one")
        sh("git", "-C", self.repo, "push", "-q", "origin", "main")
        self.wt = os.path.join(self.d, "project", "worktrees", "task", "repo")
        os.makedirs(os.path.dirname(self.wt))
        sh("git", "-C", self.repo, "worktree", "add", "-q", "-b", "feat", self.wt)

    def test_clean_and_on_remote_is_removed(self):
        r = done(self.wt)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(self.wt))

    def test_uncommitted_change_stays(self):
        open(os.path.join(self.wt, "b"), "w").write("x")
        r = done(self.wt)
        self.assertEqual(r.returncode, 1)
        self.assertIn("not committed", r.stdout)
        self.assertTrue(os.path.exists(self.wt))

    def test_commit_on_a_branch_with_no_remote_is_removed_and_the_branch_stays(self):
        open(os.path.join(self.wt, "b"), "w").write("x")
        sh("git", "-C", self.wt, "add", "b")
        sh("git", "-C", self.wt, "commit", "-qm", "two")
        r = done(self.wt)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(self.wt))
        self.assertIn("feat", sh("git", "-C", self.repo, "branch").stdout)       # the commit is on it

    def test_commit_only_a_detached_head_holds_stays(self):
        sh("git", "-C", self.wt, "checkout", "-q", "--detach")
        open(os.path.join(self.wt, "b"), "w").write("x")
        sh("git", "-C", self.wt, "add", "b")
        sh("git", "-C", self.wt, "commit", "-qm", "two")
        r = done(self.wt)
        self.assertEqual(r.returncode, 1)
        self.assertIn("detached", r.stdout)
        self.assertTrue(os.path.exists(self.wt))

    def test_main_repository_is_never_removed(self):
        r = done(self.repo)
        self.assertEqual(r.returncode, 1)
        self.assertTrue(os.path.exists(self.repo))

    def test_something_running_in_it_stays(self):
        p = subprocess.Popen(["sleep", "30"], cwd=self.wt)
        try:
            r = done(self.wt)
            self.assertEqual(r.returncode, 1)
            self.assertIn("running", r.stdout)
            self.assertIn(f"pid {p.pid} (sleep 30", r.stdout)     # says what holds it
        finally:
            p.kill()

    def test_a_process_naming_it_only_in_its_arguments_holds_it(self):
        p = subprocess.Popen(["sh", "-c", "sleep 30; true", "arg", self.wt], cwd="/")
        try:
            r = done(self.wt)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn(f"pid {p.pid}", r.stdout)
        finally:
            p.kill()

    def test_a_file_or_an_option_value_inside_it_holds_it(self):
        for arg in (os.path.join(self.wt, "a"), "--config=" + os.path.join(self.wt, "a")):
            p = subprocess.Popen(["sh", "-c", "sleep 30; true", "arg", arg], cwd="/")
            try:
                r = done(self.wt)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(f"pid {p.pid}", r.stdout)
            finally:
                p.kill()

    def test_the_callers_own_idle_leftover_is_stopped_but_another_ones_is_not(self):
        data = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, data, True)
        env = dict(os.environ, XDG_DATA_HOME=data, HIVEMUX_LANG="en", CLAUDE_PID="999999")
        other = subprocess.Popen(["sleep", "30"], cwd=self.wt)
        try:
            r = subprocess.run([sys.executable, BIN, "done", self.wt], cwd="/", env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)               # not in a ledger: listed, not stopped
            self.assertIsNone(other.poll())
            start = " ".join(subprocess.run(["ps", "-o", "lstart=", "-p", str(other.pid)], capture_output=True, text=True).stdout.split())
            os.makedirs(os.path.join(data, "hivemux"))
            tr = os.path.join(data, "t.jsonl")
            open(os.path.join(data, "hivemux", "agent-procs.tsv"), "w").write(f"{other.pid}\t{start}\t0\tag1\t{tr}\t{os.getpid()}\t1\n")
            r = subprocess.run([sys.executable, BIN, "done", self.wt], cwd="/", env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)               # its subagent still runs: listed, not stopped
            self.assertIsNone(other.poll())
            os.makedirs(os.path.join(data, "t", "subagents"))
            open(os.path.join(data, "t", "subagents", "agent-ag1.meta.json"), "w").write('{"finished": true}')
            r = subprocess.run([sys.executable, BIN, "done", self.wt], cwd="/", env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn(str(other.pid), r.stdout)
            self.assertFalse(os.path.exists(self.wt))
        finally:
            other.kill()

    def test_a_cd_and_background_subshell_is_found_by_its_parents_not_its_env(self):
        # `cd X && cmd &` leaves a bash subshell whose env cannot be read: the owner is found up the process tree
        data = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, data, True)
        top = subprocess.Popen(["sh", "-c", f"cd '{self.wt}' && sleep 30 & wait"], cwd="/")
        try:
            time.sleep(1)
            env = dict(os.environ, XDG_DATA_HOME=data, HIVEMUX_LANG="en", CLAUDE_PID="999999")
            r = subprocess.run([sys.executable, BIN, "done", self.wt], cwd="/", env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, r.stdout)             # started under another Claude: listed, not stopped
            env["CLAUDE_PID"] = str(top.pid)
            r = subprocess.run([sys.executable, BIN, "done", self.wt], cwd="/", env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)  # under the caller's own Claude: stopped
            self.assertFalse(os.path.exists(self.wt))
        finally:
            top.kill()
            subprocess.run(["pkill", "-9", "-P", str(top.pid)], capture_output=True)

    def test_an_orphan_of_ppid_1_is_the_callers_by_its_pane_in_its_env(self):
        # the real `cd X && cmd &` from a Claude Bash call: the tool's shell exits, the child is left under launchd (ppid 1), the
        # process tree no longer leads to the Claude. Its env still names the pane: the caller's pane stops it, another pane only lists it
        data, fake = tempfile.mkdtemp(), tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, data, True)
        self.addCleanup(shutil.rmtree, fake, True)
        open(os.path.join(fake, "tmux"), "w").write("#!/bin/sh\n[ \"$1\" = display ] && echo 4242\nexit 0\n")
        os.chmod(os.path.join(fake, "tmux"), 0o755)
        pidfile = os.path.join(data, "orphan.pid")
        code = ("import os,sys,time\nif os.fork(): sys.exit(0)\nos.setsid()\nopen(sys.argv[1],'w').write(str(os.getpid()))\ntime.sleep(60)")
        child_env = dict(os.environ, TMUX_PANE="%7")
        subprocess.run([sys.executable, "-c", code, pidfile], cwd=self.wt, env=child_env)
        for _ in range(50):
            if os.path.exists(pidfile) and open(pidfile).read():
                break
            time.sleep(0.1)
        pid = int(open(pidfile).read())
        self.addCleanup(lambda: subprocess.run(["kill", "-9", str(pid)], capture_output=True))
        try:
            ppid = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
            self.assertEqual(ppid, "1", "the child must be an orphan")
            base = dict(os.environ, XDG_DATA_HOME=data, HIVEMUX_LANG="en", CLAUDE_PID="999999", TMUX="/x,4242,0", PATH=fake + os.pathsep + os.environ["PATH"])
            r = subprocess.run([sys.executable, BIN, "done", self.wt], cwd="/", env={**base, "TMUX_PANE": "%8"}, capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)     # another pane's: listed, not stopped
            self.assertEqual(subprocess.run(["kill", "-0", str(pid)], capture_output=True).returncode, 0)
            self.assertTrue(os.path.exists(self.wt))
            r = subprocess.run([sys.executable, BIN, "done", self.wt], cwd="/", env={**base, "TMUX_PANE": "%7"}, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)     # the caller's pane: stopped, folder removed
            self.assertIn(str(pid), r.stdout)
            self.assertFalse(os.path.exists(self.wt))
        finally:
            subprocess.run(["kill", "-9", str(pid)], capture_output=True)

    def test_it_names_the_server_its_port_and_who_started_it(self):
        import socket
        s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
        env = dict(os.environ, CLAUDE_PID="999999", TMUX_PANE="%nopane")
        p = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=self.wt, env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(50):
                with socket.socket() as c:
                    if c.connect_ex(("127.0.0.1", port)) == 0:
                        break
                time.sleep(0.1)
            r = done(self.wt)
            self.assertEqual(r.returncode, 1)
            self.assertIn(f"pid {p.pid}", r.stdout)
            self.assertIn(f"port {port}", r.stdout, probe(p.pid))
            self.assertIn("the session that started it is gone", r.stdout)
        finally:
            p.kill()

    def test_a_server_under_a_shell_is_named_by_what_listens(self):
        import socket
        s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
        p = subprocess.Popen(["sh", "-c", f"'{sys.executable}' -m http.server {port} --bind 127.0.0.1 >/dev/null 2>&1 & wait"], cwd=self.wt,
                             start_new_session=True)
        try:
            for _ in range(50):
                with socket.socket() as c:
                    if c.connect_ex(("127.0.0.1", port)) == 0:
                        break
                time.sleep(0.1)
            r = done(self.wt)
            self.assertEqual(r.returncode, 1)
            self.assertIn(f"pid {p.pid} (", r.stdout)               # the top one, once
            self.assertIn(f"port {port}", r.stdout, probe(p.pid))
            self.assertIn("http.server", r.stdout)
            self.assertEqual(r.stdout.count("pid "), 1, r.stdout)
        finally:
            os.killpg(p.pid, 9)

    def test_calling_it_from_inside_is_not_use(self):
        r = sh(sys.executable, BIN, "done", cwd=self.wt)       # no path: the worktree you are in
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(self.wt))

    def test_a_stash_of_the_repository_does_not_block(self):
        open(os.path.join(self.repo, "a"), "w").write("2")
        sh("git", "-C", self.repo, "stash")
        r = done(self.wt)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(self.wt))

    def test_ignored_files_left_behind_do_not_keep_the_folder(self):
        open(os.path.join(self.repo, ".gitignore"), "w").write("node_modules/\n")
        sh("git", "-C", self.repo, "add", ".gitignore")
        sh("git", "-C", self.repo, "commit", "-qm", "ignore")
        sh("git", "-C", self.repo, "push", "-q", "origin", "main")
        wt2 = os.path.join(self.d, "project", "worktrees", "task2", "repo")
        os.makedirs(os.path.dirname(wt2))
        sh("git", "-C", self.repo, "worktree", "add", "-q", "-b", "feat2", wt2)
        os.makedirs(os.path.join(wt2, "node_modules", "x"))
        open(os.path.join(wt2, "node_modules", "x", "f"), "w").write("1")
        r = done(wt2)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(wt2))


if __name__ == "__main__":
    unittest.main()
