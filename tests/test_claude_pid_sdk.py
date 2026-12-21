import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "bin", "hivemux-claude-pid")

# A pane with no @claude_pid whose shell is 100
FAKE_TMUX = r'''#!/bin/bash
[ "$1" = display ] && echo 100
exit 0
'''

# One process, 200, under that shell
FAKE_PS = r'''#!/bin/bash
case "$*" in
  *ppid=,pid=,comm=*) echo "100 200 $FAKE_COMM" ;;
  *args=*) echo "$FAKE_ARGS" ;;
esac
exit 0
'''


class ClaudePidTest(unittest.TestCase):
    def found(self, comm, args):
        with tempfile.TemporaryDirectory() as tmp:
            for name, body in (("tmux", FAKE_TMUX), ("ps", FAKE_PS)):
                with open(os.path.join(tmp, name), "w") as f:
                    f.write(body)
                os.chmod(os.path.join(tmp, name), 0o755)
            env = dict(os.environ, PATH=tmp + os.pathsep + os.environ.get("PATH", ""), FAKE_COMM=comm, FAKE_ARGS=args)
            env.pop("TMUX_BIN", None)
            env["TMUX_BIN"] = os.path.join(tmp, "tmux")
            return subprocess.run(["bash", SCRIPT, "%1"], env=env, capture_output=True, text=True,
                                  timeout=60).stdout.strip()

    def test_api_terminal_is_found_without_a_record(self):
        self.assertEqual(self.found("/v/bin/python", "/v/bin/python /h/bin/hivemux-sdk --resume s1"), "200")
        self.assertEqual(self.found("python3.12", "python3.12 -u /h/bin/hivemux-sdk"), "200")

    def test_other_python_programs_are_left_alone(self):
        self.assertEqual(self.found("python3", "python3 server.py"), "")
        self.assertEqual(self.found("python3", "python3 edit.py /h/bin/hivemux-sdk"), "")


if __name__ == "__main__":
    unittest.main()
