"""A preview office (HIVEMUX_OFFICE_PORT) keeps its own port file: it overwrote the live office's, and the office button
opened the preview."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, subprocess, sys, tempfile, unittest
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "hivemux-office")
CODE = ("import importlib.machinery as m, importlib.util as u, os, sys; sys.path.insert(0, os.path.dirname(sys.argv[1])); l = m.SourceFileLoader('hmo', sys.argv[1]); "
        "o = u.module_from_spec(u.spec_from_loader('hmo', l)); l.exec_module(o); print(o.PORT_FILE)")
READ = CODE.replace("print(o.PORT_FILE)", "os.makedirs(os.path.dirname(o.PORT_FILE), exist_ok=True); open(o.PORT_FILE, 'w').write(sys.argv[2]); print(o.file_port())")


def port_file(env_port):
    env = {k: v for k, v in os.environ.items() if k != "HIVEMUX_OFFICE_PORT"}
    env["XDG_DATA_HOME"] = "/nonexistent-hm"
    if env_port:
        env["HIVEMUX_OFFICE_PORT"] = env_port
    return subprocess.run([sys.executable, "-c", CODE, BIN], env=env, capture_output=True, text=True, timeout=30).stdout.strip()


class PreviewPortFile(unittest.TestCase):
    def test_live_and_preview_files_differ(self):
        self.assertEqual(port_file(None), "/nonexistent-hm/hivemux/office/port")
        self.assertEqual(port_file("47500"), "/nonexistent-hm/hivemux/office/port-47500")


    def test_live_office_skips_a_preview_port(self):
        # a preview wrote 47500 into the live file before the fix: the office button must reach the live office again
        def read(written, env_port=None):
            env = {k: v for k, v in os.environ.items() if k != "HIVEMUX_OFFICE_PORT"}
            env["XDG_DATA_HOME"] = tempfile.mkdtemp()
            if env_port:
                env["HIVEMUX_OFFICE_PORT"] = env_port
            return subprocess.run([sys.executable, "-c", READ, BIN, written], env=env, capture_output=True, text=True, timeout=30).stdout.strip()
        self.assertEqual(read("47500"), "47380")
        self.assertEqual(read("47381"), "47381")
        self.assertEqual(read("47500", "47500"), "47500")


if __name__ == "__main__":
    unittest.main()
