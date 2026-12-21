import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, subprocess, sys, tempfile, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUTOSAVE = os.path.join(ROOT, "bin", "hivemux-autosave")


class AutosaveTimer(unittest.TestCase):
    """bin/hivemux-autosave --tick against a private tmux server (TMUX_TMPDIR): no #() job, one self-rescheduling timer"""
    def setUp(self):
        self.d = tempfile.mkdtemp(dir="/tmp")
        self.env = dict(os.environ, TMUX_TMPDIR=self.d, TMPDIR=self.d)
        self.env.pop("TMUX", None)
        self.save = os.path.join(self.d, "save.sh")
        with open(self.save, "w") as f:
            f.write("#!/bin/sh\ntouch %s/ran\n" % self.d)
        os.chmod(self.save, 0o755)
        self.tmux("new-session", "-d", "-s", "t")
        self.tmux("set", "-g", "@resurrect-save-script-path", self.save)
        self.tmux("set", "-g", "@continuum-save-interval", "5")
        self.tmux("set", "-g", "@hivemux-autosave-gen", "g1")

    def tearDown(self):
        subprocess.run(["tmux", "kill-server"], env=self.env, capture_output=True)
        import shutil
        shutil.rmtree(self.d, ignore_errors=True)

    def tmux(self, *a):
        return subprocess.run(["tmux", *a], env=self.env, capture_output=True, text=True).stdout

    def tick(self, gen="g1"):
        subprocess.run([AUTOSAVE, "--tick", gen], check=True, env=self.env)
        return os.path.exists(os.path.join(self.d, "ran"))

    def test_tick_saves(self):
        self.assertTrue(self.tick())
        self.assertTrue(self.tmux("show", "-gqv", "@continuum-save-last-timestamp").strip().isdigit())

    def test_an_older_timer_does_nothing(self):
        self.assertFalse(self.tick("old"))

    def test_nosave_server_does_not_save(self):
        self.tmux("set", "-g", "@hivemux-nosave", "1")
        self.assertFalse(self.tick())

    def test_interval_zero_is_off(self):
        self.tmux("set", "-g", "@continuum-save-interval", "0")
        self.assertFalse(self.tick())

    def test_arm_names_a_new_timer_and_the_tick_reschedules(self):
        subprocess.run([AUTOSAVE, "--arm"], check=True, env=self.env)
        gen = self.tmux("show", "-gqv", "@hivemux-autosave-gen").strip()
        self.assertNotEqual(gen, "g1")
        self.assertFalse(self.tick("g1"))              # the first chain ended / 첫 줄은 끝났다
        self.assertTrue(self.tick(gen))

    def test_status_right_has_no_command_job(self):
        conf = open(os.path.join(ROOT, "share", "hivemux.tmux")).read()
        line = [l for l in conf.splitlines() if l.startswith("set -g status-right ")][0]
        self.assertNotIn("#(", line)


class OfficeMenuCache(unittest.TestCase):
    def test_polls_share_one_read_but_answering_reads_again(self):
        sys.path.insert(0, os.path.join(ROOT, "bin"))
        loader = importlib.machinery.SourceFileLoader("office", os.path.join(ROOT, "bin", "hivemux-office"))
        spec = importlib.util.spec_from_loader("office", loader)
        office = importlib.util.module_from_spec(spec)
        loader.exec_module(office)
        calls = []
        office.tmux = lambda *a: calls.append(a) or ""
        office.MENU_SEEN.clear()
        office.menu("%1"); office.menu("%1"); office.menu("%1")
        self.assertEqual(len(calls), 1)
        office.menu("%1", fresh=True)
        self.assertEqual(len(calls), 2)
        office.menu("%2")
        self.assertEqual(len(calls), 3)


if __name__ == "__main__":
    unittest.main()
