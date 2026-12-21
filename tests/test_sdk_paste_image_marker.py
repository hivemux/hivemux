import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import re
import tempfile
import textwrap
import unittest

SDK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "hivemux-sdk")


def load_paste_handler():
    """Takes the SDK's own bracketed-paste key handler and image_paths out of the source (prompt_toolkit is not installed)."""
    src = open(SDK, encoding="utf-8").read()
    ns = {"os": os, "re": re}
    for start_mark, end_mark in (("IMAGE_EXT = ", "\n\n"), ("def image_paths(", "\n\n\n")):
        a = src.index(start_mark)
        exec(compile(src[a:src.index(end_mark, a)], SDK, "exec"), ns)
    a = src.index("    @keys.add(Keys.BracketedPaste)\n")
    a = src.index("    def _(event):\n", a)
    b = src.index("    PIECE = ", a)
    code = textwrap.dedent(src[a:b]).replace("def _(event)", "def paste(event)", 1)
    exec(compile(code, SDK, "exec"), ns)
    return ns["paste"], ns


class FakeBuffer:
    def __init__(self):
        self.text = ""

    def insert_text(self, s):
        self.text += s


class FakeEvent:
    def __init__(self, data):
        self.data = data
        self.current_buffer = FakeBuffer()


class PasteImageMarkerTest(unittest.TestCase):
    def test_pasted_image_path_shows_as_image_marker_not_the_path(self):
        # a pasted temp image file path stands as "[Image #1]" in the input, and the file is kept for sending
        paste, ns = load_paste_handler()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "hivemux-paste-shot.png")
            with open(path, "wb") as f:
                f.write(b"\x89PNG\r\n")
            st = {"img": 0, "pasted": {}, "pastes": {}}
            ns["st"] = st
            ev = FakeEvent(path + "\n")
            paste(ev)
            self.assertEqual(ev.current_buffer.text, "[Image #1]")
            self.assertNotIn(path, ev.current_buffer.text)
            self.assertEqual(st["pasted"], {1: path})

            ev2 = FakeEvent(path)
            paste(ev2)
            self.assertEqual(ev2.current_buffer.text, "[Image #2]")


if __name__ == "__main__":
    unittest.main()
