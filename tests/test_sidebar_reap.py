"""A window left with only a sidebar closes at once: `reap <window>` looks at that window alone, `reap` at every window from one list."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, shutil, subprocess, sys, tempfile, time, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envprobe  # noqa: E402

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")


@unittest.skipUnless(envprobe.tmux_server(), "this environment cannot start a tmux server")
class Reap(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE")}
        self.env["TMUX_TMPDIR"] = self.d
        self.env["HIVEMUX_LANG"] = "en"
        self.t("new-session", "-d", "-s", "r", "-x", "100", "-y", "30", "sleep 600")
        self.addCleanup(lambda: self.t("kill-server"))
        for _ in range(600):            # the state, not a guess: the session is listed before the first test step (a loaded machine starts tmux late)
            if self.t("list-sessions", "-F", "#{session_name}").split() == ["r"]:
                break
            time.sleep(.1)

    def t(self, *a):
        return subprocess.run(["tmux", *a], capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL).stdout

    def windows(self):
        return self.t("list-windows", "-F", "#{window_id}").split()

    def lone_sidebar_window(self):
        w = self.t("new-window", "-d", "-P", "-F", "#{window_id}", "sleep 600").strip()
        self.t("select-pane", "-t", w, "-T", "hivemux-sidebar")
        return w

    def reap(self, *a):
        subprocess.run([os.path.join(BIN, "hivemux-sidebar"), "reap", *a], env=self.env, capture_output=True, timeout=300, stdin=subprocess.DEVNULL)

    def test_reap_one_window_closes_it_and_only_it(self):
        keep = self.windows()[0]
        a, b = self.lone_sidebar_window(), self.lone_sidebar_window()
        self.reap(a)
        self.assertEqual(sorted(self.windows()), sorted([keep, b]))

    def test_reap_all_closes_every_window_that_holds_only_sidebars(self):
        keep = self.windows()[0]
        self.lone_sidebar_window(); self.lone_sidebar_window()
        self.reap()
        self.assertEqual(self.windows(), [keep])

    def test_a_window_with_a_work_pane_stays(self):
        w = self.lone_sidebar_window()
        self.t("split-window", "-d", "-t", w, "sleep 600")
        self.reap(w); self.reap()
        self.assertIn(w, self.windows())


if __name__ == "__main__":
    unittest.main()
