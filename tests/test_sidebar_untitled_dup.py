"""hivemux-sidebar ensure on a real tmux server: a pane started with the sidebar view but without the title
(its creator's title call never ran) counts as a sidebar. 12-19 20:01 under load such panes were missed by every
title check: windows got 2-3 sidebars (resting ones too) at widths 29-90. Ensure keeps one per window, titled,
at the set width."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import shutil
import stat
import subprocess
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
SOCK = f"hmsbdup{os.getpid()}"
ENV = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_TMPDIR", "TMUX_PANE")}
# stands in for the view: its start command names hivemux-sidebar-view; ignores the redraw/wake signals
VIEW = "trap '' USR1 USR2; : hivemux-sidebar-view; while :; do sleep 1; done"


def tmux(*a):
    return subprocess.run(["tmux", "-f", "/dev/null", "-L", SOCK, *a], capture_output=True, text=True, timeout=20, env=ENV)


@unittest.skipUnless(shutil.which("tmux"), "tmux missing")
class UntitledSidebar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        bindir = os.path.join(self.tmp, "bin")
        os.mkdir(bindir)
        wrap = os.path.join(bindir, "tmux")
        with open(wrap, "w") as f:
            f.write(f'#!/bin/sh\nexec {shutil.which("tmux")} -L {SOCK} "$@"\n')
        os.chmod(wrap, os.stat(wrap).st_mode | stat.S_IXUSR)
        self.env = dict(ENV, PATH=bindir + os.pathsep + ENV["PATH"], TMPDIR=self.tmp, HIVEMUX_LANG="en")
        r = tmux("new-session", "-d", "-s", "p", "-x", "200", "-y", "30", "sh", "-c", "while :; do sleep 1; done")
        self.assertEqual(r.returncode, 0, r.stderr)
        tmux("set", "-g", "@hivemux-sidebar-width", "73")
        self.win = tmux("display", "-p", "-t", "p", "#{window_id}").stdout.strip()

    def tearDown(self):
        tmux("kill-server")
        shutil.rmtree(self.tmp, ignore_errors=True)

    def split(self, width, title=None):
        first = tmux("list-panes", "-t", self.win, "-F", "#{pane_id}").stdout.split()[0]
        p = tmux("split-window", "-hbdf", "-l", str(width), "-t", first, "-P", "-F", "#{pane_id}", VIEW).stdout.strip()
        if title:
            tmux("select-pane", "-t", p, "-T", title)
        return p

    def ensure(self):
        subprocess.run(["bash", os.path.join(BIN, "hivemux-sidebar"), "ensure", self.win], env=self.env, timeout=60,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def views(self):
        out = tmux("list-panes", "-t", self.win, "-F", "#{pane_id} #{pane_title} #{pane_width} #{pane_start_command}").stdout
        return [l.split()[:3] for l in out.splitlines() if "hivemux-sidebar-view" in l]

    def test_extra_untitled_sidebars_close(self):
        # wooriga-web-app-all:1 at 21:23: one titled at 73, two untitled at 53 and 31
        self.split(31)
        self.split(53)
        keep = self.split(40, "hivemux-sidebar")
        self.ensure()
        v = self.views()
        self.assertEqual(len(v), 1, v)
        self.assertEqual(v[0], [keep, "hivemux-sidebar", "73"])

    def test_lone_untitled_sidebar_gets_title_no_new_one(self):
        p = self.split(29)
        self.ensure()
        v = self.views()
        self.assertEqual(len(v), 1, v)
        self.assertEqual(v[0][:2], [p, "hivemux-sidebar"])
        self.assertEqual(tmux("show", "-pv", "-t", p, "allow-set-title").stdout.strip(), "off")

    def test_view_titles_its_own_pane(self):
        src = open(os.path.join(BIN, "hivemux_sidebar_view.py"), encoding="utf-8").read()
        self.assertIn('tmux("select-pane", "-t", ME, "-T", "hivemux-sidebar"', src)


if __name__ == "__main__":
    unittest.main()
