"""Switching between sessions never changes the sidebar's width: a session made while a screen is attached is sized (session-created
hook, presize) before it is shown, so its sidebar does not widen with the window and snap back. Runs on its own tmux server."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import fcntl, os, pty, select, shutil, struct, subprocess, tempfile, termios, time, unittest

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@unittest.skipUnless(shutil.which("tmux"), "no tmux")
class SessionSwitchWidth(unittest.TestCase):
    def test_width_never_changes(self):
        D = tempfile.mkdtemp(dir="/tmp")
        self.addCleanup(shutil.rmtree, D, True)
        env = {**os.environ, "TMUX_TMPDIR": D}
        env.pop("TMUX", None)

        def t(*a):
            return subprocess.run(["tmux", *a], env=env, capture_output=True, text=True).stdout
        self.addCleanup(t, "kill-server")
        t("-f", "/dev/null", "new-session", "-d", "-s", "A", "-x", "200", "-y", "50", "sleep 1000")
        t("source-file", R + "/share/hivemux.tmux")
        t("split-window", "-hbdf", "-l", "32", "-t", "A:0.0", "exec sleep 1000")
        t("select-pane", "-t", "A:0.0", "-T", "hivemux-sidebar")
        t("set", "-g", "@hivemux-sidebar-width", "32")
        m, sl = pty.openpty()
        fcntl.ioctl(sl, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 200, 0, 0))
        p = subprocess.Popen(["tmux", "attach", "-t", "A"], env=env, stdin=sl, stdout=sl, stderr=sl, start_new_session=True)
        self.addCleanup(p.kill)

        def drain(sec):
            e = time.time() + sec
            while time.time() < e:
                if select.select([m], [], [], 0.05)[0]:
                    os.read(m, 65536)

        def widths():
            return [int(l.split()[1]) for l in t("list-panes", "-a", "-F", "#{pane_title} #{pane_width}").splitlines() if l.startswith("hivemux-sidebar")]
        drain(2)
        t("new-session", "-d", "-s", "B", "sleep 1000")
        t("split-window", "-hbdf", "-l", "32", "-t", "B:0.0", "exec sleep 1000")
        t("select-pane", "-t", "B:0.0", "-T", "hivemux-sidebar")
        drain(1.5)
        for i in range(6):
            t("switch-client", "-t", "B" if i % 2 == 0 else "A")
            for _ in range(20):
                drain(0.04)
                self.assertEqual(set(widths()), {32})


    def test_two_screens_of_different_sizes(self):
        """A small screen on session B, a big one switching between A and B: the sidebar stays 32 and the small screen's windows fit it."""
        D = tempfile.mkdtemp(dir="/tmp")
        self.addCleanup(shutil.rmtree, D, True)
        env = {**os.environ, "TMUX_TMPDIR": D}
        env.pop("TMUX", None)

        def t(*a):
            return subprocess.run(["tmux", *a], env=env, capture_output=True, text=True).stdout
        self.addCleanup(t, "kill-server")
        t("-f", "/dev/null", "new-session", "-d", "-s", "A", "-x", "200", "-y", "50", "sleep 1000")
        t("set", "-g", "@hivemux-sidebar-width", "32")
        t("set", "-g", "@hivemux-sidebar", "off")      # ensure would add real sidebars beside the stand-ins
        t("source-file", R + "/share/hivemux.tmux")
        time.sleep(0.5)       # the file's own run-shell reads the saved width; set ours after it
        t("set", "-g", "@hivemux-sidebar-width", "32")
        t("split-window", "-hbdf", "-l", "32", "-t", "A:0.0", "exec sleep 1000")
        t("select-pane", "-t", "A:0.0", "-T", "hivemux-sidebar")
        ptys = []

        def attach(session, rows, cols):
            m, sl = pty.openpty()
            fcntl.ioctl(sl, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
            p = subprocess.Popen(["tmux", "attach", "-t", session], env=env, stdin=sl, stdout=sl, stderr=sl, start_new_session=True)
            self.addCleanup(p.kill)
            ptys.append(m)

        def drain(sec):
            e = time.time() + sec
            while time.time() < e:
                for m in ptys:
                    if select.select([m], [], [], 0.01)[0]:
                        os.read(m, 65536)

        def widths():
            return [int(l.split()[1]) for l in t("list-panes", "-a", "-F", "#{pane_title} #{pane_width}").splitlines() if l.startswith("hivemux-sidebar")]
        t("new-session", "-d", "-s", "B", "-x", "120", "-y", "40", "sleep 1000")
        t("split-window", "-hbdf", "-l", "32", "-t", "B:0.0", "exec sleep 1000")
        t("select-pane", "-t", "B:0.0", "-T", "hivemux-sidebar")
        attach("B", 40, 120)     # the small screen sits on B
        drain(1)
        attach("A", 50, 200)     # the big screen
        drain(2)
        big = t("list-clients", "-F", "#{client_width} #{client_name}").split("\n")
        big = [l.split()[1] for l in big if l.startswith("200 ")][0]
        for i in range(8):
            t("switch-client", "-c", big, "-t", "B" if i % 2 == 0 else "A")
            for _ in range(10):
                drain(0.03)
                self.assertEqual(set(widths()), {32})
        # the small screen's own session still fits it (nothing was grown to the big screen's size)
        t("switch-client", "-c", big, "-t", "A")
        drain(0.3)
        self.assertEqual(t("display", "-p", "-t", "B:0", "#{window_width}").strip(), "120")


if __name__ == "__main__":
    unittest.main()
