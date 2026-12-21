import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_prompt_name", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_prompt_name", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)


def prompt_text(text):
    """The report's words for a prompt; the function took a transcript line once, and takes the text now"""
    try:
        return team._prompt_text(text)
    except AttributeError:
        return team._prompt_text({"type": "user", "message": {"role": "user", "content": text}})


class PromptNameTest(unittest.TestCase):
    def test_hivemux_request_shows_only_its_name(self):
        s = "(hivemux diet) The conversation is large. Bring /a/b/notes.md up to date within 3000 letters."
        self.assertEqual(prompt_text(s), "(hivemux diet)")

    def test_plain_prompt_unchanged(self):
        self.assertEqual(prompt_text("fix the bug in /a/b.py"), "fix the bug in /a/b.py")


if __name__ == "__main__":
    unittest.main()
