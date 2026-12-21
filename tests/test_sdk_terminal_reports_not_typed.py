import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import re
import textwrap
import unittest

SDK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "hivemux-sdk")


class FakeParser:
    """Stands in for prompt_toolkit's Vt100Parser: records what would be read as keys."""
    fed = []

    def feed(self, data):
        FakeParser.fed.append(data)

    def flush(self):
        pass


def install_filter():
    """Runs the SDK's own Vt100Parser patch (prompt_toolkit is not installed here) on the fake parser."""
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


class ReportsNotTypedTest(unittest.TestCase):
    def test_mode_report_never_reaches_the_input(self):
        install_filter()
        FakeParser.fed = []
        p = FakeParser()
        p.feed("a\x1b[?2026;2$yb")
        p.flush()
        self.assertEqual("".join(FakeParser.fed), "ab")


if __name__ == "__main__":
    unittest.main()
