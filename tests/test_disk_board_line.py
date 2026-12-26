import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_dl", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_dl", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)


class DiskBoardLine(unittest.TestCase):
    def test_low_disk_gives_one_board_line_and_none_once_space_is_back(self):
        with tempfile.TemporaryDirectory() as d:
            tdir = team.team_dir(d)
            os.makedirs(tdir)
            open(os.path.join(tdir, "board.md"), "w").write("## For the user\n- a\n")
            self.assertNotIn("%", team.board_of(d)["text"])
            os.makedirs(os.path.join(d, ".hivemux"), exist_ok=True)
            low = os.path.join(d, ".hivemux", "disk-low.md")
            open(low, "w").write("# Disk low\n\nFree 7% < 10% (knob tidy.free_pct).\n\n- 59.0 GB ~/Library/Developer (outside hivemux, nothing is deleted)\n- 8.2 GB ~/.cache (outside hivemux, nothing is deleted)\n")
            text = team.board_of(d)["text"]
            lines = [l for l in text.splitlines() if "7%" in l]
            self.assertEqual(len(lines), 1)
            self.assertIn("~/Library/Developer 59 GB", lines[0])
            self.assertIn("~/.cache 8 GB", lines[0])
            os.remove(low)
            self.assertNotIn("7%", team.board_of(d)["text"])


if __name__ == "__main__":
    unittest.main()
