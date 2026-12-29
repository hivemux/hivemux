"""The live office reads only its own ports from its port file: a preview's 47500 written there must not be used."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, subprocess, sys, tempfile, unittest
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "hivemux-office")
CODE = ("import importlib.machinery as m, importlib.util as u, os, sys; sys.path.insert(0, os.path.dirname(sys.argv[1])); "
        "l = m.SourceFileLoader('hmo', sys.argv[1]); o = u.module_from_spec(u.spec_from_loader('hmo', l)); l.exec_module(o); "
        "os.makedirs(os.path.dirname(o.PORT_FILE), exist_ok=True); open(o.PORT_FILE, 'w').write(sys.argv[2]); "
        "o.ping = lambda p: 'ours'; o.stop_old = lambda p: None; print(o.running_port())")


def running(written, env_port=None):
    env = {k: v for k, v in os.environ.items() if k != "HIVEMUX_OFFICE_PORT"}
    env["XDG_DATA_HOME"] = tempfile.mkdtemp()
    if env_port:
        env["HIVEMUX_OFFICE_PORT"] = env_port
    return subprocess.run([sys.executable, "-c", CODE, BIN, written], env=env, capture_output=True, text=True, timeout=30).stdout.strip()


class LiveSkipsPreviewPort(unittest.TestCase):
    def test_preview_port_in_live_file_ignored(self):
        self.assertNotEqual(running("47500"), "47500")

    def test_own_port_and_preview_itself(self):
        self.assertEqual(running("47381"), "47381")
        self.assertEqual(running("47500", "47500"), "47500")


if __name__ == "__main__":
    unittest.main()
