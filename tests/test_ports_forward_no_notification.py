import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util
import os
import sys
import tempfile
import types
import unittest
from importlib.machinery import SourceFileLoader

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)


def _load():
    # the script asks tmux for the language while loading; give it a stand-in so no real tmux is needed
    with tempfile.TemporaryDirectory() as d:
        fake = os.path.join(d, "tmux")
        with open(fake, "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(fake, 0o755)
        old = os.environ.get("PATH", "")
        os.environ["PATH"] = d + os.pathsep + old
        try:
            spec = importlib.util.spec_from_loader("hivemux_ports_nf", SourceFileLoader("hivemux_ports_nf", os.path.join(BIN, "hivemux-ports")))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
        finally:
            os.environ["PATH"] = old


ports = _load()


class ForwardNoNotificationTest(unittest.TestCase):
    def test_new_forwarded_port_writes_nothing_to_the_tty(self):
        with tempfile.TemporaryDirectory() as tmp:
            tty = os.path.join(tmp, "tty")
            open(tty, "w").close()
            old_data = ports.DATA
            ports.DATA = os.path.join(tmp, "data")
            try:
                p = ports.Ports("me@host", tty)
                p.listening = lambda: ({5173: "npm run dev"}, [])
                p.ssh = lambda *a, **k: types.SimpleNamespace(returncode=0, stdout="", stderr="")
                p.share = lambda: None
                orig_free = ports.free
                ports.free = lambda port: True
                try:
                    p.sync()
                finally:
                    ports.free = orig_free
                self.assertIn(5173, p.fw)          # it was forwarded
                with open(tty) as f:
                    self.assertEqual(f.read(), "")  # and no notification was sent
            finally:
                ports.DATA = old_data


if __name__ == "__main__":
    unittest.main()
