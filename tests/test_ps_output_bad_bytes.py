"""A process whose command line has a byte that is not UTF-8 (a cp949 file name) made `ps` output crash its reader
(UnicodeDecodeError killed a role's SDK; hivemux_procs.procs() made resume see no holder). Every ps call read as text must say errors="replace"."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import glob
import os
import re
import subprocess
import sys
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)

CALL = re.compile(r"\b(subprocess\.(?:run|check_output|Popen)|\w+)\(\s*(\[\s*[\"'](?:/bin/)?ps[\"']|\w+)")


def bad_ps_reads(text):
    """lines that run ps (literal argv, a name bound to a ps argv, or a helper) as text without errors="""
    lines = text.splitlines()
    ps_names = set(re.findall(r"^\s*(\w+)\s*=\s*\[\s*[\"'](?:/bin/)?ps[\"']", text, re.M))
    # helpers like run(cmd) that already pass errors= for every caller
    safe_helpers = set(re.findall(r"^def (\w+)\(.*\n(?:[ \t]+.*\n){0,6}?[ \t]+return subprocess\.run\([^\n]*errors=", text, re.M))
    bad = []
    for i, l in enumerate(lines):
        for m in CALL.finditer(l):
            fn, arg = m[1], m[2]
            if not (arg.startswith("[") or arg in ps_names):
                continue
            if not fn.startswith("subprocess."):
                if fn not in safe_helpers:
                    bad.append(i + 1)  # ps through a helper that does not say errors=
                continue
            call = " ".join(lines[i:i + 3])
            if "text=True" in call and "errors=" not in call:
                bad.append(i + 1)
    return bad


class PsReadSafely(unittest.TestCase):
    def test_ps_text_reads_replace_bad_bytes(self):
        bad = []
        for f in glob.glob(os.path.join(BIN, "hivemux*")):
            if f.endswith((".pyc", ".md")) or os.path.isdir(f):
                continue
            try:
                text = open(f, encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                continue
            bad += [f"{os.path.basename(f)}:{n}" for n in bad_ps_reads(text)]
        self.assertEqual(bad, [])

    def test_lint_sees_ps_through_a_name(self):
        src = 'PS = ["ps", "-ax"]\nsubprocess.run(PS, capture_output=True, text=True).stdout\n'
        self.assertEqual(bad_ps_reads(src), [2])
        self.assertEqual(bad_ps_reads(src.replace("text=True", 'text=True, errors="replace"')), [])
        helper = 'def run(cmd):\n    return subprocess.run(cmd, capture_output=True, text=True)\nrun(["ps", "-ax"])\n'
        self.assertEqual(bad_ps_reads(helper), [3])
        self.assertEqual(bad_ps_reads(helper.replace("text=True", 'text=True, errors="replace"')), [])

    def test_procs_survives_a_non_utf8_command_line(self):
        import hivemux_procs
        p = subprocess.Popen([sys.executable.encode(), b"-c", b"import time; time.sleep(30)", b"q\xc7\xd1q"])
        try:
            table = hivemux_procs.procs()
            self.assertIn(p.pid, table)
            self.assertIn("time.sleep(30)", table[p.pid][4])
        finally:
            p.kill()
            p.wait()


if __name__ == "__main__":
    unittest.main()
