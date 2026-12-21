"""A git install takes the newest release tag, never the default branch: what is merged but not yet
released reaches nobody, at install or at update."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import shutil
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


class InstallFollowsTagsTest(unittest.TestCase):
    def test_install_and_update_take_release_tags(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "src")
            os.makedirs(os.path.join(src, "bin"))
            for sub in ("share", "examples"):
                os.makedirs(os.path.join(src, sub))
                open(os.path.join(src, sub, "keep"), "w").close()
            shutil.copy(os.path.join(ROOT, "bin", "hivemux-update"), os.path.join(src, "bin"))
            ran = os.path.join(d, "ran")

            def release(version, extra=None):
                # a stand-in hivemux: its version, and what it was asked to do
                p = os.path.join(src, "bin", "hivemux")
                with open(p, "w") as f:
                    f.write('#!/bin/bash\nVERSION="%s"\necho "$*" >> "%s"\n' % (version, ran))
                os.chmod(p, 0o755)
                p = os.path.join(src, "bin", "hivemux-office")
                with open(p, "w") as f:
                    f.write("#!/bin/bash\nexit 0\n")
                os.chmod(p, 0o755)
                if extra:
                    open(os.path.join(src, "bin", extra), "w").close()
                git(src, "add", "-A")
                git(src, "commit", "-q", "-m", version)

            git(d, "init", "-q", "src")
            release("0.1.1")
            git(src, "tag", "v0.1.1")
            release("0.1.2", extra="unreleased")  # merged, not released

            fake = os.path.join(d, "fakebin")
            os.mkdir(fake)
            for name, body in (("tmux", "exit 0\n"), ("curl", "exit 1\n")):
                with open(os.path.join(fake, name), "w") as f:
                    f.write("#!/bin/bash\n" + body)
                os.chmod(os.path.join(fake, name), 0o755)
            dest = os.path.join(d, "install")
            env = dict(os.environ, PATH=fake + ":/usr/bin:/bin:/usr/sbin:/sbin", HOME=d, XDG_DATA_HOME=d,
                       HIVEMUX_LANG="en", HIVEMUX_REPO="file://" + src, HIVEMUX_DIR=dest,
                       GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
            r = subprocess.run(["bash", os.path.join(ROOT, "install.sh")], env=env, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            version = lambda: read(os.path.join(dest, "bin", "hivemux")).split('"')[1]
            self.assertEqual(version(), "0.1.1", "the release, not the default branch")
            self.assertFalse(os.path.exists(os.path.join(dest, "bin", "unreleased")))
            self.assertIn("setup --yes", read(ran))

            # a new release: the update takes its tag, still not what is merged after it
            git(src, "tag", "v0.1.2")
            release("0.1.3", extra="later")
            os.makedirs(os.path.join(d, "hivemux"), exist_ok=True)
            with open(os.path.join(d, "hivemux", "update-new"), "w") as f:
                f.write("0.1.2\n")
            r = subprocess.run([os.path.join(dest, "bin", "hivemux-update"), "--bg"], env=env,
                               stdin=subprocess.DEVNULL, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(version(), "0.1.2")
            self.assertFalse(os.path.exists(os.path.join(dest, "bin", "later")))
            self.assertIn("setup --again", read(ran))

            # installing again over the copy lands on the newest tag too
            r = subprocess.run(["bash", os.path.join(ROOT, "install.sh")], env=env, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(version(), "0.1.2")


if __name__ == "__main__":
    unittest.main()
