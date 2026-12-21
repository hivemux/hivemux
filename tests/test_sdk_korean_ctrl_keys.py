import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import re
import textwrap
import unittest

SDK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "hivemux-sdk")


def make_parser():
    """Runs the SDK's own Vt100Parser patch (prompt_toolkit is not installed here) on a fake parser."""
    class FakeParser:
        fed = []

        def feed(self, data):
            self.fed.append(data)

        def flush(self):
            pass

    src = open(SDK, encoding="utf-8").read()
    start = src.index("    from prompt_toolkit.input.vt100_parser import Vt100Parser\n")
    end_mark = "        Vt100Parser._hm_reports = True\n"
    end = src.index(end_mark, start) + len(end_mark)
    code = textwrap.dedent(src[start:end]).replace(
        "from prompt_toolkit.input.vt100_parser import Vt100Parser\n", "", 1)
    ns = {
        "re": re,
        "Vt100Parser": FakeParser,
        "ANSI_SEQUENCES": {"\x1b[27;2;13~": 1, "\x1b[13;2u": 1},
        "WHEEL_KEYS": re.compile(r"\x1b\[900([12])~"),
        "WHEEL": [None],
    }
    exec(compile(code, SDK, "exec"), ns)
    return FakeParser


def keys_read(data):
    parser = make_parser()
    p = parser()
    p.feed(data)
    p.flush()
    return "".join(parser.fed)


class KoreanCtrlKeysTest(unittest.TestCase):
    def test_ctrl_letter_in_korean_mode_is_the_latin_ctrl_key(self):
        # Ctrl+C in Korean mode is the jamo ㅊ (U+314A = 12618); Ctrl+A is ㅁ, Ctrl+D is ㅇ
        self.assertEqual(keys_read("\x1b[27;5;12618~"), "\x03")
        self.assertEqual(keys_read("\x1b[27;5;12609~"), "\x01")
        self.assertEqual(keys_read("\x1b[12618;5u"), "\x03")

    def test_ctrl_latin_letter_still_works(self):
        self.assertEqual(keys_read("\x1b[27;5;99~"), "\x03")

    def test_shift_space_is_a_space(self):
        out = keys_read("a\x1b[27;2;32~b")
        self.assertEqual(out, "a b")
        self.assertNotIn("[27;", out)


if __name__ == "__main__":
    unittest.main()
