"""A process whose command line has a byte that is not UTF-8 (a cp949 file name) made `ps` output crash its reader
(UnicodeDecodeError killed a role's SDK). Every ps call read as text must say errors="replace"."""
import glob
import os
import re
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")


class PsReadSafely(unittest.TestCase):
    def test_ps_text_reads_replace_bad_bytes(self):
        bad = []
        for f in glob.glob(os.path.join(BIN, "hivemux*")):
            if f.endswith((".pyc", ".md")) or os.path.isdir(f):
                continue
            try:
                lines = open(f, encoding="utf-8").read().splitlines()
            except (UnicodeDecodeError, OSError):
                continue
            for i, l in enumerate(lines):
                if re.search(r'subprocess\.run\(\s*\["ps"', l):
                    call = " ".join(lines[i:i + 3])
                    if "text=True" in call and "errors=" not in call:
                        bad.append(f"{os.path.basename(f)}:{i + 1}")
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
