"""Switching between sessions never changes the sidebar's width: a session made while a screen is attached is sized (session-created
hook, presize) before it is shown, so its sidebar does not widen with the window and snap back. Runs on its own tmux server."""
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


if __name__ == "__main__":
    unittest.main()
