import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
spec = importlib.util.spec_from_file_location("hivemux_sidebar_view", os.path.join(BIN, "hivemux_sidebar_view.py"))
view = importlib.util.module_from_spec(spec)
spec.loader.exec_module(view)

FAKE_TMUX = """#!/bin/sh
echo "$@" >> "$FAKE_LOG"
case "$1" in
  display) echo "0 0" ;;
esac
exit 0
"""


class RestShSignalTest(unittest.TestCase):
    def start(self):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", d]))
        tmux = os.path.join(d, "tmux")
        with open(tmux, "w") as f:
            f.write(FAKE_TMUX)
        os.chmod(tmux, 0o755)
        calls, log = os.path.join(d, "calls"), os.path.join(d, "errors.log")
        env = dict(os.environ, FAKE_LOG=calls, TMUX_PANE="%7")
        p = subprocess.Popen(["/bin/sh", "-c", view.REST_SH, os.path.join(d, "view"), tmux, log],
                             stdin=subprocess.PIPE, env=env, start_new_session=True)
        self.addCleanup(lambda: (p.poll() is None and p.kill(), p.wait(), p.stdin.close()))
        end = time.time() + 5
        while time.time() < end:  # it is resting once it has set the mark and asked for the active pane
            if os.path.exists(calls) and "display" in open(calls).read():
                break
            time.sleep(.02)
        time.sleep(.3)  # let it reach its wait loop
        return p, log

    def test_ctrl_c_does_not_end_resting_shell(self):
        p, _ = self.start()
        p.send_signal(signal.SIGINT)
        time.sleep(.5)
        self.assertIsNone(p.poll(), "a resting sidebar must survive INT")

    def test_term_is_written_down(self):
        p, log = self.start()
        p.send_signal(signal.SIGTERM)
        p.wait(timeout=5)
        self.assertTrue(os.path.exists(log), "TERM left no trace in the log")
        self.assertIn("ended", open(log).read())


FLAKY_TMUX = """#!/bin/sh
echo "$@" >> "$FAKE_LOG"
n=$(wc -l < "$FAKE_LOG")
if [ "$n" -le "$FAKE_FAILS" ]; then echo "no server running on /private/tmp/tmux-501/default" >&2; exit 1; fi
case "$1" in display) echo "0 0" ;; esac
exit 0
"""


class RestShServerBusyTest(unittest.TestCase):
    def run_rest(self, fails, wait):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", d]))
        tmux = os.path.join(d, "tmux")
        with open(tmux, "w") as f:
            f.write(FLAKY_TMUX)
        os.chmod(tmux, 0o755)
        # the sidebar it falls back to ("$0") is a script that leaves a trace
        view_sh = os.path.join(d, "view")
        with open(view_sh, "w") as f:
            f.write("#!/bin/sh\ntouch %s/started\n" % d)
        os.chmod(view_sh, 0o755)
        calls = os.path.join(d, "calls")
        env = dict(os.environ, FAKE_LOG=calls, FAKE_FAILS=str(fails), TMUX_PANE="%7")
        p = subprocess.Popen(["/bin/sh", "-c", view.REST_SH, view_sh, tmux, os.path.join(d, "errors.log")],
                             stdin=subprocess.PIPE, env=env, start_new_session=True)
        self.addCleanup(lambda: (p.poll() is None and p.kill(), p.wait(), p.stdin.close()))
        time.sleep(wait)
        return d, p

    def test_busy_server_is_tried_again_and_the_mark_gets_set(self):
        d, p = self.run_rest(2, 1.5)
        self.assertIsNone(p.poll(), "it should be resting")
        self.assertFalse(os.path.exists(os.path.join(d, "started")))
        self.assertIn("set -p -t %7 @hivemux-rest 1", open(os.path.join(d, "calls")).read())

    def test_unreachable_server_goes_on_as_sidebar_not_stuck(self):
        d, p = self.run_rest(10 ** 6, 4)
        self.assertTrue(os.path.exists(os.path.join(d, "started")), "an unmarked resting shell is never woken")


if __name__ == "__main__":
    unittest.main()
