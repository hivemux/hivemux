"""The desktop notice for a task names the task, never the window on screen. Real tmux, a pty as the terminal: the bytes
the terminal receives are the task's title, then the notice, then (later) tmux's own title again for every client."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util, os, pty, re, select, subprocess, sys, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
spec = importlib.util.spec_from_file_location("hivemux_sidebar_view_title", os.path.join(HERE, "..", "bin", "hivemux_sidebar_view.py"))
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)


def tm(*a):
    return subprocess.run(["tmux", *a], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout


class TitleOrder(unittest.TestCase):
    def test_task_title_then_notice_then_tmux_title_back(self):
        tm("-f", "/dev/null", "new-session", "-d", "-s", "proj", "-n", "claude", "-x", "80", "-y", "24")
        self.addCleanup(tm, "kill-server")
        tm("new-window", "-t", "proj", "-n", "claude")           # same session, same window name: same tmux title
        w = tm("list-windows", "-t", "proj", "-F", "#{window_id}").split()
        tm("select-window", "-t", w[0])
        tm("set", "-g", "set-titles", "on")
        tm("set", "-g", "set-titles-string", "#S / #W")
        tm("set", "-g", "allow-passthrough", "all")
        pid, fd = pty.fork()
        if pid == 0:
            os.environ["TERM"] = "xterm-256color"
            os.execvp("tmux", ["tmux", "attach", "-t", "proj"])
        self.addCleanup(lambda: (os.close(fd), os.waitpid(pid, 0)) and None)

        def drain(t):
            out, end = b"", time.time() + t
            while time.time() < end:
                if select.select([fd], [], [], 0.05)[0]:
                    try: out += os.read(fd, 65536)
                    except OSError: break
            return out
        drain(1.0)
        tty = tm("display", "-p", "-t", w[1], "#{pane_tty}").strip()
        def raw(osc):                 # what the sidebar's send_raw writes to its pane
            with open(tty, "w") as f:
                f.write("\x1bPtmux;" + osc.replace("\x1b", "\x1b\x1b") + "\x1b\\")
        old = sv.send_raw, sv.TITLE_BACK
        sv.send_raw, sv.TITLE_BACK = raw, 0.3
        self.addCleanup(lambda: setattr(sv, "send_raw", old[0]) or setattr(sv, "TITLE_BACK", old[1]))
        p = {"pane_id": "%1", "window_id": w[1], "session_name": "proj", "window_name": "claude", "@claude_name": "Fix login",
             "@claude_state": "wait", "@claude_state_at": "2"}
        seen, sent = {"%1": ("run", "1")}, {}
        sv.notify_changes([p], seen, sent, 1000.0, True)
        got = drain(1.5)
        mine = re.search(rb"\x1b\]2;Fix login\x07\x1b\]777;notify;Fix login;", got)
        self.assertTrue(mine, got)                                # the task's title right before the notice, one write
        after = got[mine.end():]
        self.assertIn(b"proj / claude", after)                    # tmux's own title again
        self.assertNotIn(b"proj / claude", got[:mine.start()])    # nothing set the shown window's title in between


if __name__ == "__main__":
    unittest.main()
