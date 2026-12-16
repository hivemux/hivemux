"""`hivemux update` (bin/hivemux-update --yes) on a git install: it finds the newer release, takes that release's
tag in place, and runs `setup --again` on the new version, leaving no pending-update note behind."""
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")


def read(p):
    with open(p) as f:
        return f.read()


def git(cwd, *args):
    env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main",
                           "-c", "commit.gpgsign=false", *args], cwd=cwd, env=env, check=True,
                          capture_output=True, text=True).stdout.strip()


def script(path, body):
    with open(path, "w") as f:
        f.write("#!/bin/bash\n" + body)
    os.chmod(path, 0o755)


class UpdateHivemuxInPlaceTest(unittest.TestCase):
    def test_update_yes_moves_a_git_install_to_the_newer_release(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "src")
            os.makedirs(os.path.join(src, "bin"))
            for sub in ("share", "examples"):
                os.makedirs(os.path.join(src, sub))
                open(os.path.join(src, sub, "keep"), "w").close()
            with open(os.path.join(ROOT, "bin", "hivemux-update")) as f:
                upd = f.read()
            with open(os.path.join(src, "bin", "hivemux-update"), "w") as f:
                f.write(upd)
            os.chmod(os.path.join(src, "bin", "hivemux-update"), 0o755)
            ran = os.path.join(d, "ran")

            def release(version):
                script(os.path.join(src, "bin", "hivemux"),
                       'VERSION="%s"\necho "$*" >> "%s"\n' % (version, ran))
                script(os.path.join(src, "bin", "hivemux-office"), "exit 0\n")
                git(src, "add", "-A")
                git(src, "commit", "-q", "-m", version)
                git(src, "tag", "v" + version)

            git(d, "init", "-q", "src")
            release("0.1.1")

            fake = os.path.join(d, "fakebin")
            os.mkdir(fake)
            script(os.path.join(fake, "tmux"), "exit 0\n")
            # offline except for the version feed, which is a local file
            script(os.path.join(fake, "curl"), 'u="${@: -1}"; case "$u" in file://*) cat "${u#file://}" ;; *) exit 1 ;; esac\n')
            feed = os.path.join(d, "version.json")
            dest = os.path.join(d, "install")
            env = dict(os.environ, PATH=fake + ":/usr/bin:/bin:/usr/sbin:/sbin", HOME=d, XDG_DATA_HOME=d,
                       HIVEMUX_LANG="en", HIVEMUX_REPO="file://" + src, HIVEMUX_DIR=dest,
                       HIVEMUX_UPDATE_FEED="file://" + feed, HIVEMUX_UPDATE_GITHUB="file://" + os.path.join(d, "none"),
                       GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
            with open(feed, "w") as f:
                f.write('{"version": "0.1.1"}')
            r = subprocess.run(["bash", os.path.join(ROOT, "install.sh")], env=env, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            version = lambda: read(os.path.join(dest, "bin", "hivemux")).split('"')[1]
            self.assertEqual(version(), "0.1.1")

            # already newest: nothing to do
            r = subprocess.run([os.path.join(dest, "bin", "hivemux-update"), "--yes"], env=env,
                               stdin=subprocess.DEVNULL, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("Up to date (0.1.1)", r.stdout)

            # a newer release comes out; the user runs `hivemux update`
            release("0.1.2")
            with open(feed, "w") as f:
                f.write('{"version": "0.1.2"}')
            r = subprocess.run([os.path.join(dest, "bin", "hivemux-update"), "--yes"], env=env,
                               stdin=subprocess.DEVNULL, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("Installed 0.1.1 · new 0.1.2", r.stdout)
            self.assertIn("✓ hivemux 0.1.1 → 0.1.2", r.stdout)
            self.assertEqual(version(), "0.1.2")
            self.assertIn("setup --again", read(ran))
            self.assertFalse(os.path.exists(os.path.join(d, "hivemux", "update-new")))


if __name__ == "__main__":
    unittest.main()
