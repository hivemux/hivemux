import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, subprocess, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "bin", "hivemux-save-command")


class SaveCommand(unittest.TestCase):
    def test_gives_the_command_a_pane_shell_started_from_one_cached_ps(self):
        shell = subprocess.Popen(["bash", "-c", "sleep 30 & wait"])
        tmp = tempfile.mkdtemp()
        try:
            time.sleep(0.5)
            env = dict(os.environ, TMPDIR=tmp)
            r = subprocess.run([SCRIPT, str(shell.pid)], env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(r.stdout.strip(), "sleep 30")
            self.assertTrue(any(n.startswith("hivemux-ps-") for n in os.listdir(tmp)))        # one ps, kept
            r = subprocess.run([SCRIPT, "999999"], env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(r.stdout.strip(), "")                                             # a pane with nothing running
        finally:
            subprocess.run(["pkill", "-P", str(shell.pid)])
            shell.kill()


if __name__ == "__main__":
    unittest.main()
