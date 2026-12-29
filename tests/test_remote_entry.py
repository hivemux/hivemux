import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import shutil
import subprocess
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")


class RemoteEntryTest(unittest.TestCase):
    """`hivemux remote` runs the add-on hivemux-remote-team with four env vars, or says it is a paid add-on."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hivemux-remote-entry-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE")}
        self.env.update(PATH=self.tmp + ":/usr/bin:/bin", HOME=self.tmp, LANG="en_US.UTF-8")
        self.env.pop("HX_STATE", None)

    def run_(self, *a):
        return subprocess.run([os.path.join(BIN, "hivemux"), "remote", *a], env=self.env, capture_output=True, text=True, timeout=30)

    def test_without_the_add_on_one_line_and_exit_64(self):
        r = self.run_("status")
        self.assertEqual((r.returncode, r.stdout), (64, ""))
        self.assertEqual(r.stderr.strip(), "Remote is a paid add-on: https://hivemux.dev")

    def test_the_line_is_in_the_users_language(self):
        self.env["LANG"] = "ko_KR.UTF-8"
        self.assertIn("유료", self.run_().stderr)

    def test_with_the_add_on_it_gets_args_and_three_env_vars(self):
        p = os.path.join(self.tmp, "hivemux-remote-team")
        with open(p, "w") as f:
            f.write('#!/bin/sh\necho "$*|$HIVEMUX_BIN|$HX_OFFICE|$HX_STATE|$HX_BIN"\n')
        os.chmod(p, 0o755)
        r = self.run_("pair", "x")
        parts = r.stdout.strip().split("|")
        self.assertEqual(parts[0], "pair x")
        self.assertTrue(parts[1].endswith("/bin") and parts[2] == parts[1] + "/hivemux-office")
        self.assertEqual(parts[3], os.path.join(self.tmp, ".local/share/hivemux/remote"))
        self.assertEqual(parts[4], parts[1] + "/hivemux")

    def test_the_core_tmux_key_binary_is_not_the_entry(self):
        self.assertTrue(os.path.exists(os.path.join(BIN, "hivemux-remote")))
        self.assertEqual(self.run_().returncode, 64)


if __name__ == "__main__":
    unittest.main()
