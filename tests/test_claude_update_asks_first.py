import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "bin", "hivemux-claude-update")


class ClaudeUpdateAsksFirstTest(unittest.TestCase):
    def run_update(self, latest, args=()):
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "fakebin")
            os.mkdir(fake)
            marker = os.path.join(d, "updated")

            def put(name, body):
                p = os.path.join(fake, name)
                with open(p, "w") as f:
                    f.write("#!/bin/bash\n" + body)
                os.chmod(p, 0o755)

            put("claude", 'if [ "$1" = update ]; then touch "%s"; echo updating; exit 0; fi\necho "1.0.0 (Claude Code)"\n' % marker)
            put("tmux", "exit 0\n")
            put("mktemp", 'exec /usr/bin/mktemp "%s/tmp.XXXXXX"\n' % d)
            put("brew", 'touch "%s"\n' % marker)
            put("curl", 'echo \'{"version":"%s"}\'\n' % latest)
            env = dict(os.environ, PATH=fake + ":/usr/bin:/bin:/usr/sbin:/sbin",
                       HOME=d, XDG_DATA_HOME=d, TMPDIR=d, HIVEMUX_LANG="en")
            r = subprocess.run([SCRIPT, *args], env=env, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=120)
            return os.path.exists(marker), r.stdout + r.stderr

    def test_newer_version_not_installed_without_asking(self):
        updated, out = self.run_update("2.0.0")
        self.assertFalse(updated, out)

    def test_yes_skips_the_question(self):
        updated, out = self.run_update("2.0.0", ("--yes",))
        self.assertTrue(updated, out)


if __name__ == "__main__":
    unittest.main()
