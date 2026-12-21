import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "bin", "hivemux-claude-update")


class ClaudeUpdateUnquarantineTest(unittest.TestCase):
    def test_cask_upgrade_removes_quarantine_from_new_binary(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            fake = os.path.join(d, "fakebin")
            cask = os.path.join(d, "Caskroom", "claude-code", "1.0.0")
            os.makedirs(fake)
            os.makedirs(cask)
            log = os.path.join(d, "xattr.log")
            real = os.path.join(cask, "claude")

            def put(path, body):
                with open(path, "w") as f:
                    f.write("#!/bin/bash\n" + body)
                os.chmod(path, 0o755)

            put(real, 'echo "1.0.0 (Claude Code)"\n')
            os.symlink(real, os.path.join(fake, "claude"))
            put(os.path.join(fake, "tmux"), "exit 0\n")
            put(os.path.join(fake, "mktemp"), 'exec /usr/bin/mktemp "%s/tmp.XXXXXX"\n' % d)
            put(os.path.join(fake, "brew"), 'echo \'#!/bin/bash\necho "2.0.0 (Claude Code)"\' > "%s"\n' % real)
            put(os.path.join(fake, "curl"), 'echo \'{"version":"2.0.0"}\'\n')
            put(os.path.join(fake, "xattr"), 'echo "$@" >> "%s"\n' % log)
            env = dict(os.environ, PATH=fake + ":/usr/bin:/bin:/usr/sbin:/sbin",
                       HOME=d, XDG_DATA_HOME=d, TMPDIR=d, HIVEMUX_LANG="en")
            r = subprocess.run([SCRIPT, "--yes"], env=env, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=120)
            out = r.stdout + r.stderr
            self.assertTrue(os.path.exists(log), out)
            with open(log) as f:
                self.assertIn("com.apple.quarantine", f.read())


if __name__ == "__main__":
    unittest.main()
