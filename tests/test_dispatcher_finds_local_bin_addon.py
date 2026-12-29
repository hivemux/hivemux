"""An add-on linked in ~/.local/bin is found by the dispatcher when PATH lacks it (launchd's PATH): `hivemux remote ...` must reach the
add-on, not print "paid add-on" and exit 64 (the Keeper login agent restarted for ever on that)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, shutil, subprocess, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "hivemux")


class LocalBinAddon(unittest.TestCase):
    def run_remote(self, home, path):
        env = {"HOME": home, "PATH": path, "XDG_DATA_HOME": os.path.join(home, "data")}
        return subprocess.run([BIN, "remote", "hello"], env=env, capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)

    def test_addon_in_home_local_bin_is_found_with_a_bare_path(self):
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home, True)
        os.makedirs(os.path.join(home, ".local", "bin"))
        x = os.path.join(home, ".local", "bin", "hivemux-remote-team")
        with open(x, "w") as f:
            f.write("#!/bin/sh\necho addon-ran \"$@\"\n")
        os.chmod(x, 0o755)
        r = self.run_remote(home, "/usr/bin:/bin")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "addon-ran hello"), r.stderr)

    def test_no_addon_still_exits_64(self):
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home, True)
        self.assertEqual(self.run_remote(home, "/usr/bin:/bin").returncode, 64)

    def test_suite_never_reaches_the_real_local_bin(self):
        # a test with a narrow PATH and the real HOME must not see the developer's add-ons
        self.assertEqual(os.environ.get("HIVEMUX_NO_LOCAL_BIN"), "1")
        env = dict(os.environ, PATH="/usr/bin:/bin")
        r = subprocess.run([BIN, "remote", "hello"], env=env, capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 64, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
