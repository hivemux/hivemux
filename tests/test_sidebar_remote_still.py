import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import shutil
import stat
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
VIEW = os.path.join(BIN, "hivemux_sidebar_view.py")
if not os.path.exists(VIEW):
    VIEW = os.path.join(BIN, "hivemux-sidebar-view")

# no terminal here: run the sidebar with the terminal calls stubbed / 터미널이 없어서 터미널 호출을 대신한다
RUNNER = r'''
import os, runpy, sys, termios, tty
termios.tcgetattr = lambda fd: []
termios.tcsetattr = lambda *a: None
tty.setcbreak = lambda *a: None
os.get_terminal_size = lambda *a: os.terminal_size((30, 40))
view = sys.argv[1]
sys.argv = [view]
sys.path.insert(0, os.path.dirname(view))
runpy.run_path(view, run_name="__main__")
'''

FAKE = r'''#!/usr/bin/env python3
import os, re, sys, time
log = os.environ["FAKE_LOG"]
remote = os.environ.get("FAKE_REMOTE") == "1"
now = str(int(time.time()))
sidebar = {"pane_id": "%1", "session_name": "proj", "window_id": "@1", "window_name": "side",
           "pane_title": "hivemux-sidebar", "window_active": "1", "session_attached": "1",
           "pane_active": "0", "pane_current_command": "python3", "window_index": "0"}
work = {"pane_id": "%2", "session_name": "proj", "window_id": "@1", "window_name": "w",
        "pane_title": "", "window_active": "1", "session_attached": "1", "pane_active": "1",
        "pane_current_command": "claude", "window_index": "0", "@claude_session": "s1",
        "@claude_state": "run", "@claude_state_at": now, "pane_width": "100", "pane_height": "40"}
glob = {"@hivemux-remote-clients": " c1 " if remote else "", "pid": "1"}
def sub(fmt, d):
    return re.sub(r"#\{([^}]*)\}", lambda m: d.get(m.group(1), ""), fmt)
args = sys.argv[1:]
cmds, cur = [], []
for a in args:
    if a == ";":
        cmds.append(cur); cur = []
    else:
        cur.append(a)
cmds.append(cur)
with open(log, "a") as f:
    f.write(" ".join(args) + "\n")
for c in cmds:
    if not c:
        continue
    if c[0] == "list-panes":
        fmt = c[c.index("-F") + 1]
        for d in (sidebar, work):
            print(sub(fmt, d))
    elif c[0] == "list-clients":
        fmt = c[c.index("-F") + 1]
        if remote:
            print(sub(fmt, {"client_name": "c1", "window_id": "@1"}))
        print(sub(fmt, {"client_name": "local", "window_id": "@9"}))
    elif c[0] == "display":
        fmt = c[-1]
        d = dict(glob)
        if "-t" in c and "window_id" in fmt:
            d.update(sidebar)
        print(sub(fmt, d))
    elif c[0] == "show":
        print(glob.get(c[-1], ""))
'''


class RemoteStillTest(unittest.TestCase):
    def run_sidebar(self, remote):
        d = tempfile.mkdtemp()                  # owned by this run; removed after the child is gone
        self.addCleanup(shutil.rmtree, d, True)
        fake = os.path.join(d, "tmux")
        with open(fake, "w") as f:
            f.write(FAKE)
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
        log = os.path.join(d, "log")
        open(log, "w").close()
        env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"], FAKE_LOG=log,
                   FAKE_REMOTE="1" if remote else "0", TMUX_PANE="%1", TMUX="/x,1,0", HOME=d, TMPDIR=d,
                   XDG_DATA_HOME=d, HIVEMUX_LANG="en", TERM="xterm-256color")
        runner = os.path.join(d, "runner.py")
        with open(runner, "w") as f:
            f.write(RUNNER)
        r, w = os.pipe()
        p = subprocess.Popen(["python3", runner, os.path.abspath(VIEW)], env=env, stdin=r,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def lines():
            with open(log) as f:
                return f.read().splitlines()
        try:
            end = time.time() + 12          # wait on what the run did, then a short settle, not a fixed time
            while time.time() < end and not any("@claude_spin" in c and " set " in " " + c for c in lines()) and not (remote and any(c.startswith("list-clients") or "list-clients" in c for c in lines())):
                time.sleep(0.1)
            time.sleep(1.5)
        finally:
            p.kill()
            p.wait()
            os.close(r)
            os.close(w)
        return lines()

    def test_spinner_still_while_remote_attached(self):
        calls = self.run_sidebar(remote=False)
        self.assertTrue(any("@claude_spin" in c and " set " in " " + c for c in calls),
                        "control: the spinner runs with no remote screen")
        calls = self.run_sidebar(remote=True)
        self.assertFalse([c for c in calls if c.startswith("set") and "@claude_spin" in c and "-gu" not in c],
                         "no spinner step may be sent while a remote screen is attached")


if __name__ == "__main__":
    unittest.main()
