import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import stat
import subprocess
import tempfile
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
OPEN_UI = os.path.join(ROOT, "bin", "hivemux-open-ui")

# A stand-in tmux: the pane shows a line naming a file with a line number. / 가짜 tmux: 칸 출력에 파일 경로와 줄 번호가 있다.
FAKE = r'''#!/bin/sh
case "$1" in
  display) echo "$FAKE_CWD" ;;
  capture-pane) printf 'Claude edited src/app.py:42 just now\n' ;;
  show)
    case "$*" in *@hivemux-editor*) echo vscode ;; esac ;;
esac
exit 0
'''


class OpenPathsTest(unittest.TestCase):
    def test_option_o_popup_lists_the_path_and_enter_opens_it_at_the_line(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            os.makedirs(os.path.join(d, "proj", "src"))
            target = os.path.join(d, "proj", "src", "app.py")
            open(target, "w").close()
            fake = os.path.join(d, "tmux")
            with open(fake, "w") as f:
                f.write(FAKE)
            os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
            dry = os.path.join(d, "dry")
            env = dict(os.environ, PATH=d + os.pathsep + os.environ.get("PATH", ""),
                       HOME=d, XDG_DATA_HOME=d, HIVEMUX_LANG="en", HIVEMUX_DRYRUN=dry,
                       FAKE_CWD=os.path.join(d, "proj"), TERM="xterm")

            # the list a user sees when pressing Option+O
            lst = subprocess.run(["python3", OPEN_UI, "%1", "--list"], env=env,
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(lst.stdout.strip(), "src/app.py:42 -> " + target, lst.stderr)

            # the popup itself, run without a terminal (none is available to tests): Enter on the selected path
            drive = (
                "import importlib.machinery, importlib.util, os, sys\n"
                "sys.path.insert(0, %r)\n"
                "import hivemux_popup\n"
                "class Scr:\n"
                "    def __init__(self, *a, **k): self.fd, self.out = r, sys.stdout\n"
                "    def start(self): return self\n"
                "    def end(self): pass\n"
                "r, w = os.pipe(); os.write(w, b'\\r')\n"
                "hivemux_popup.Screen = Scr\n"
                "os.get_terminal_size = lambda *a: os.terminal_size((100, 30))\n"
                "sys.argv = ['hivemux-open-ui', '%%1', 'client1']\n"
                "l = importlib.machinery.SourceFileLoader('open_ui', %r)\n"
                "m = importlib.util.module_from_spec(importlib.util.spec_from_loader('open_ui', l))\n"
                "l.exec_module(m)\n"
                "m.main()\n" % (os.path.join(ROOT, "bin"), OPEN_UI))
            p = subprocess.run(["python3", "-I", "-c", drive], env=env, capture_output=True,
                               text=True, timeout=60)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("app.py:42", p.stdout)
            with open(dry) as f:
                calls = f.read().splitlines()
        url = "vscode://file" + urllib.parse.quote(target) + ":42"
        self.assertEqual(len(calls), 1, calls)
        self.assertTrue(calls[0].endswith("hivemux-os open " + url), calls[0])


if __name__ == "__main__":
    unittest.main()
