"""bin/hivemux-switch: a bigger screen switching to a session a smaller screen sits on never gets a frame with the sidebar
stretched (windows are grown first), prev/next/last and session:window work, and the small screen keeps its fit.
Own tmux server."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import collections, fcntl, os, pty, re, select, shutil, struct, subprocess, tempfile, termios, time, unittest

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SW = R + "/bin/hivemux-switch"


@unittest.skipUnless(shutil.which("tmux"), "no tmux")
class HivemuxSwitch(unittest.TestCase):
    def setUp(self):
        self.D = tempfile.mkdtemp(dir="/tmp")
        self.addCleanup(shutil.rmtree, self.D, True)
        self.env = {**os.environ, "TMUX_TMPDIR": self.D}
        self.env.pop("TMUX", None)
        self.addCleanup(self.t, "kill-server")
        self.ptys = []

    def t(self, *a):
        return subprocess.run(["tmux", *a], env=self.env, capture_output=True, text=True).stdout

    def attach(self, sess, rows, cols):
        m, sl = pty.openpty()
        fcntl.ioctl(sl, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        # one TERM wherever it runs (env -i has none, and tmux will not attach without one)
        p = subprocess.Popen(["tmux", "attach", "-t", sess], env={**self.env, "TERM": "xterm-256color"}, stdin=sl, stdout=sl, stderr=sl,
                             start_new_session=True)
        self.addCleanup(p.kill)
        self.ptys.append(m)
        return len(self.ptys) - 1

    def drain(self, sec, keep=None):
        out = b""
        e = time.time() + sec
        while time.time() < e:
            for i, m in enumerate(self.ptys):
                if select.select([m], [], [], 0.01)[0]:
                    d = os.read(m, 65536)
                    if i == keep:
                        out += d
        return out

    def build(self):
        t = self.t
        t("-f", "/dev/null", "new-session", "-d", "-s", "A", "-x", "200", "-y", "50", "printf RRRR; sleep 1000")
        t("set", "-g", "@hivemux-sidebar", "off")          # no real sidebars beside the stand-ins
        t("source-file", R + "/share/hivemux.tmux")
        time.sleep(0.5)                                     # the file's run-shell reads the saved width; ours after it
        t("set", "-g", "@hivemux-sidebar-width", "32")
        t("new-session", "-d", "-s", "B", "-x", "120", "-y", "40", "printf RRRR; sleep 1000")
        for s in "AB":
            t("split-window", "-hbdf", "-l", "32", "-t", s + ":0.0", "printf SSSS; sleep 1000")
            t("select-pane", "-t", s + ":0.0", "-T", "hivemux-sidebar")
        self.attach("B", 40, 120)
        big_i = self.attach("A", 50, 200)
        self.drain(2)
        big = [l.split()[1] for l in self.t("list-clients", "-F", "#{client_width} #{client_name}").splitlines() if l.startswith("200 ")][0]
        return big, big_i

    def test_no_stretched_frame(self):
        big, big_i = self.build()
        buf = b""
        for i in range(6):
            subprocess.run([SW, "-c", big, "B" if i % 2 == 0 else "A"], env=self.env)
            buf += self.drain(0.5, big_i)
        # the columns the cursor moves before the main pane's RRRR: blanks, or (TERM=xterm-*) an erase plus one move
        def travel(gap):
            return gap.count(" ") + sum(int(n or 1) for n in re.findall(r"\x1b\[(\d*)C", gap))
        offs = collections.Counter(travel(m.group(1)) for m in re.finditer(r"((?: |\x1b\[\d*[XC])+)RRRR", buf.decode("latin1")))
        self.assertEqual(list(offs), [29], offs)        # SSSS + 28 blanks + the border = the 32-wide sidebar, every time
        self.assertEqual(self.t("display", "-p", "-t", "B:0", "#{window_width}").strip(), "120")

    def test_session_id_target_and_menu_rebind(self):
        big, _ = self.build()
        sid = self.t("display", "-p", "-t", "B", "#{session_id}").strip()
        subprocess.run([SW, "-c", big, sid], env=self.env)
        self.assertEqual(self.t("display", "-p", "-t", big, "#{client_session}").strip(), "B")
        # the status-line menu's "Switch To" is rebound to hivemux-switch (bin/hivemux-menu-switch)
        time.sleep(1)
        self.assertIn("hivemux-switch -c", self.t("list-keys", "-T", "root", "MouseDown3StatusLeft"))
        self.assertNotIn("switch-client -t=", self.t("list-keys", "-T", "root", "MouseDown3StatusLeft"))
        # "$3" must reach the script as text (run-shell hands the command to sh, which would expand $3)
        out = self.D + "/id"
        self.t("run-shell", "-t", "A", "printf '%s' #{q:session_id} > " + out)
        self.assertEqual(open(out).read(), self.t("display", "-p", "-t", "A", "#{session_id}").strip())

    def test_sidebar_keeps_width_in_split_window(self):
        """A window with the sidebar and two more panes: growing it scales the sidebar too; it must be given back before the
        switch shows the window (no tmux hooks here, so nothing else can fix it)"""
        t = self.t
        t("-f", "/dev/null", "new-session", "-d", "-s", "A", "-x", "200", "-y", "50", "sleep 1000")
        t("new-session", "-d", "-s", "B", "-x", "120", "-y", "40", "sleep 1000")
        t("split-window", "-hbdf", "-l", "32", "-t", "B:0.0", "sleep 1000")
        t("select-pane", "-t", "B:0.0", "-T", "hivemux-sidebar")
        t("split-window", "-h", "-t", "B:0.1", "sleep 1000")
        log = self.D + "/w"
        t("set-hook", "-g", "client-session-changed", "run-shell \"tmux list-panes -t B:0 -F '##{pane_title} ##{pane_width}' > " + log + "\"")
        self.attach("B", 40, 120)
        big_i = self.attach("A", 50, 200)
        self.drain(1.5)
        big = [l.split()[1] for l in self.t("list-clients", "-F", "#{client_width} #{client_name}").splitlines() if l.startswith("200 ")][0]
        subprocess.run([SW, "-c", big, "B"], env=self.env)
        self.drain(1)
        self.assertIn("hivemux-sidebar 32", open(log).read())

    def test_prev_next_last_and_window(self):
        big, _ = self.build()
        self.t("new-session", "-d", "-s", "C", "sleep 1000")
        self.t("new-window", "-d", "-t", "C:", "sleep 1000")
        cur = lambda: [l.split()[1] for l in self.t("list-clients", "-F", "#{client_name} #{client_session}").splitlines() if l.split()[0] == big][0]
        subprocess.run([SW, "-c", big, "next"], env=self.env)
        self.assertEqual(cur(), "B")
        subprocess.run([SW, "-c", big, "next"], env=self.env)
        self.assertEqual(cur(), "C")
        subprocess.run([SW, "-c", big, "next"], env=self.env)
        self.assertEqual(cur(), "A")
        subprocess.run([SW, "-c", big, "prev"], env=self.env)
        self.assertEqual(cur(), "C")
        subprocess.run([SW, "-c", big, "last"], env=self.env)
        self.assertEqual(cur(), "A")
        subprocess.run([SW, "-c", big, "C:1"], env=self.env)
        self.assertEqual((cur(), self.t("display", "-p", "-t", "C:", "#{window_index}").strip()), ("C", "1"))


if __name__ == "__main__":
    unittest.main()
