import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
UI = os.path.join(HERE, "..", "bin", "hivemux-ports-ui")

# a tmux that keeps global options in a json file / 전역 옵션을 파일에 두는 가짜 tmux
FAKE = r'''#!/usr/bin/env python3
import json, os, sys
p = os.environ["FAKE_STATE"]
st = json.load(open(p))
a = sys.argv[1:]
if a[:2] == ["show", "-g"]:
    for k, v in st.items():
        print(k, v)
elif a[:2] == ["show", "-gqv"]:
    print(st.get(a[2], ""))
elif a[:2] == ["set", "-gu"]:
    st.pop(a[2], None)
elif a[:2] == ["set", "-g"]:
    st[a[2]] = a[3]
json.dump(st, open(p, "w"))
'''


class PortsListDropsSilentComputer(unittest.TestCase):
    def test_list_of_computer_that_stopped_polling_is_dropped(self):
        with tempfile.TemporaryDirectory() as d:
            fb = os.path.join(d, "bin")
            os.mkdir(fb)
            t = os.path.join(fb, "tmux")
            with open(t, "w") as f:
                f.write(FAKE)
            os.chmod(t, os.stat(t).st_mode | stat.S_IEXEC)
            state = os.path.join(d, "state.json")
            now = int(time.time())
            with open(state, "w") as f:
                json.dump({
                    "@hivemux-ports-old": "5173 5173 vite",
                    "@hivemux-seen-old": str(now - 4 * 86400),
                    "@hivemux-ports-new": "3000 3000 next",
                    "@hivemux-seen-new": str(now),
                }, f)
            env = dict(os.environ, PATH=fb + os.pathsep + "/usr/bin:/bin",
                       FAKE_STATE=state, XDG_DATA_HOME=os.path.join(d, "data"),
                       HOME=d)
            r = subprocess.run([sys.executable, "-I", UI, "x", "--list"], env=env,
                               capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("localhost:3000", r.stdout)
            self.assertNotIn("5173", r.stdout)


if __name__ == "__main__":
    unittest.main()
