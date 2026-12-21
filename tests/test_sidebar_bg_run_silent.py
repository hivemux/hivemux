import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)


def load():
    py = os.path.join(BIN, "hivemux_sidebar_view.py")
    path = py if os.path.exists(py) else os.path.join(BIN, "hivemux-sidebar-view")
    loader = importlib.machinery.SourceFileLoader("hivemux_sidebar_view_bgrun", path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class BgRunSilentTest(unittest.TestCase):
    def test_helper_output_is_dropped(self):
        view = load()
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "args")
            fake = os.path.join(d, "tmux")
            with open(fake, "w") as f:
                f.write('#!/bin/sh\nfor a in "$@"; do last="$a"; done\nprintf %%s "$last" > "%s"\n' % log)
            os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
            old = view.TMUX
            view.TMUX = fake
            try:
                view.bg_run("sh", "-c", "echo Clocked in: x; echo oops >&2")
            finally:
                view.TMUX = old
            with open(log) as f:
                cmd = f.read()
            # what tmux's run-shell would run: nothing it prints may reach tmux
            r = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True)
            self.assertEqual(r.stdout, "")
            self.assertEqual(r.stderr, "")


if __name__ == "__main__":
    unittest.main()
