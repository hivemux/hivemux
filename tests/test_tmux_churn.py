import importlib.machinery, importlib.util, os, subprocess, sys, tempfile, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUTOSAVE = os.path.join(ROOT, "bin", "hivemux-autosave")


class AutosaveGate(unittest.TestCase):
    def run_gate(self, interval, last):
        with tempfile.TemporaryDirectory() as d:
            script = os.path.join(d, "save.sh")
            with open(script, "w") as f:
                f.write("#!/bin/sh\ntouch %s/ran\n" % d)
            os.chmod(script, 0o755)
            subprocess.run([AUTOSAVE, str(interval), str(last), script], check=True)
            return os.path.exists(os.path.join(d, "ran"))

    def test_not_due_does_not_run_the_real_script(self):
        self.assertFalse(self.run_gate(5, int(time.time())))

    def test_due_runs_it(self):
        self.assertTrue(self.run_gate(5, int(time.time()) - 301))

    def test_off_never_runs(self):
        self.assertFalse(self.run_gate(0, 0))

    def test_missing_values_let_the_real_script_decide(self):
        self.assertTrue(self.run_gate("", ""))

    def test_the_status_right_command_keeps_empty_options_as_arguments(self):
        """tmux runs the expanded #() through sh: an empty option must not vanish and shift the script path"""
        import re
        conf = open(os.path.join(ROOT, "share", "hivemux.tmux")).read()
        cmd = re.search(r"#\((#\{@hivemux-bin\}/hivemux-autosave [^)]*)\)", conf).group(1)
        with tempfile.TemporaryDirectory() as d:
            script = os.path.join(d, "save.sh")
            with open(script, "w") as f:
                f.write("#!/bin/sh\ntouch %s/ran\n" % d)
            os.chmod(script, 0o755)
            run = (cmd.replace("#{@hivemux-bin}", os.path.join(ROOT, "bin")).replace("#{@continuum-save-interval}", "")
                   .replace("#{@continuum-save-last-timestamp}", "").replace("#{@hivemux-continuum-save}", script))
            subprocess.run(["sh", "-c", run], check=True)
            self.assertTrue(os.path.exists(os.path.join(d, "ran")))

    def test_no_tmux_is_called(self):
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "tmux")
            with open(fake, "w") as f:
                f.write("#!/bin/sh\ntouch %s/called\n" % d)
            os.chmod(fake, 0o755)
            script = os.path.join(d, "save.sh")
            with open(script, "w") as f:
                f.write("#!/bin/sh\nexit 0\n")
            os.chmod(script, 0o755)
            subprocess.run([AUTOSAVE, "5", str(int(time.time())), script], check=True, env=dict(os.environ, PATH=d + ":" + os.environ["PATH"]))
            self.assertFalse(os.path.exists(os.path.join(d, "called")))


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
