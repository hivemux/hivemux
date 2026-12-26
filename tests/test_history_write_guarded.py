import tests  # noqa: F401  guard
import re
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "share" / "office"


class HistoryWriteGuarded(unittest.TestCase):
    def test_every_history_write_is_in_a_try(self):
        # iOS WebKit throws SecurityError for history writes in the opaque-origin shell frame
        for f in OFFICE.glob("*.[hj][ts]*"):
            for line in f.read_text(encoding="utf-8").splitlines():
                if re.search(r"history\.(replaceState|pushState)\(", line):
                    self.assertRegex(line, r"try\s*\{.*\}\s*catch", f"{f.name}: {line.strip()[:80]}")


if __name__ == "__main__":
    unittest.main()
