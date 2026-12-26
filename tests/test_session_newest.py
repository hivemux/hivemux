import tests  # noqa: F401  guard
import json
import os
import subprocess
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys_path = __import__("sys").path
sys_path.insert(0, BIN)
import hivemux_session as hs  # noqa: E402


def write(home, sid, extra=(), proj="-p"):
    d = os.path.join(home, ".claude", "projects", proj)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, sid + ".jsonl"), "w") as f:
        f.write(json.dumps({"type": "user", "message": "hi"}) + "\n")
        for r in extra:
            f.write(json.dumps(r) + "\n")
        f.write(json.dumps({"type": "last", "pad": "x" * 600000}) + "\n")   # records after it, and a big one


def cont(to):
    return {"type": "continued-in", "continuedInSessionId": to}


class Newest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.old_home = os.environ.get("HOME")
        os.environ["HOME"] = self.home
        os.environ.pop("CLAUDE_CONFIG_DIR", None)
        self.addCleanup(lambda: os.environ.__setitem__("HOME", self.old_home))

    def test_follows_the_chain_to_the_newest(self):
        write(self.home, "aaa", [cont("bbb")])
        write(self.home, "bbb", [cont("ccc")])
        write(self.home, "ccc")
        self.assertEqual(hs.newest_session("aaa"), "ccc")

    def test_no_chain_is_itself_and_missing_target_stops(self):
        write(self.home, "solo")
        self.assertEqual(hs.newest_session("solo"), "solo")
        write(self.home, "x1", [cont("gone")])
        self.assertEqual(hs.newest_session("x1"), "x1")
        self.assertEqual(hs.newest_session("nothing"), "nothing")

    def test_a_loop_ends(self):
        write(self.home, "l1", [cont("l2")])
        write(self.home, "l2", [cont("l1")])
        self.assertEqual(hs.newest_session("l1"), "l2")

    def test_chain_never_crosses_into_another_project_folder(self):
        write(self.home, "ca", [cont("cb")])
        write(self.home, "cb", [cont("cc")])
        write(self.home, "cc", proj="-other")
        self.assertEqual(hs.newest_session("ca"), "cb")

    def test_odd_ids_are_returned_unchanged(self):
        for bad in ("../x", "a*", "a/b", ""):
            self.assertEqual(hs.newest_session(bad), bad)

    def test_wrapper_resumes_the_newest_id(self):
        write(self.home, "old1", [cont("new1")])
        write(self.home, "new1")
        fake = os.path.join(self.home, "fb")
        os.makedirs(fake)
        with open(os.path.join(fake, "claude"), "w") as f:
            f.write('#!/bin/bash\necho "args=$*"\n')
        os.chmod(os.path.join(fake, "claude"), 0o755)
        env = {"PATH": fake + ":/usr/bin:/bin", "HOME": self.home, "XDG_DATA_HOME": os.path.join(self.home, "d")}
        r = subprocess.run(["bash", os.path.join(BIN, "hivemux-claude"), "--resume", "old1", "-n", "x y"], env=env,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.strip(), "args=--resume new1 -n x y", r.stderr)
        for flag in ("--resume=old1", "-r=old1"):
            r = subprocess.run(["bash", os.path.join(BIN, "hivemux-claude"), flag], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.stdout.strip(), "args=" + flag.split("=")[0] + "=new1", r.stderr)
        r = subprocess.run(["bash", os.path.join(BIN, "hivemux-claude"), "--resume", "plain"], env=env,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.strip(), "args=--resume plain", r.stderr)


if __name__ == "__main__":
    unittest.main()
