"""A preview office (HIVEMUX_OFFICE_PORT) keeps its own port file: it overwrote the live office's, and the office button
opened the preview."""
import os, subprocess, sys, unittest
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "hivemux-office")
CODE = ("import importlib.machinery as m, importlib.util as u, os, sys; sys.path.insert(0, os.path.dirname(sys.argv[1])); l = m.SourceFileLoader('hmo', sys.argv[1]); "
        "o = u.module_from_spec(u.spec_from_loader('hmo', l)); l.exec_module(o); print(o.PORT_FILE)")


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


if __name__ == "__main__":
    unittest.main()
