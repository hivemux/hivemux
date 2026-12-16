"""Answering a waiting Claude from the bee office: the office reads the approval dialog off the pane's screen, and a click on an
option presses that option's number in the pane; a stale click (the dialog changed) presses nothing."""
import importlib.machinery
import importlib.util
import os
import sys
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")

sys.path.insert(0, BIN)

SCREEN = """ Bash command
   rm -rf build

 Do you want to proceed?
 ❯ 1. Yes
   2. Yes, and don't ask again for rm commands
   3. No, and tell Claude what to do differently (esc)

 Esc to cancel
"""


def load():
    loader = importlib.machinery.SourceFileLoader("hivemux_office_answer", os.path.join(BIN, "hivemux-office"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


class OfficeAnswerTest(unittest.TestCase):
    def setUp(self):
        self.office = load()
        self.sent = []

        def tmux(*a):
            if a[0] == "capture-pane":
                return SCREEN
            self.sent.append(a)
            return ""

        patch = mock.patch.object(self.office, "tmux", tmux)
        patch.start()
        self.addCleanup(patch.stop)
        self.office.MENU_SEEN.clear()

    def test_clicking_an_option_presses_its_number_in_the_pane(self):
        m = self.office.menu("%7", fresh=True)
        self.assertEqual([o["n"] for o in m["options"]], [1, 2, 3])
        self.assertEqual(m["options"][1]["label"], "Yes, and don't ask again for rm commands")
        ok = self.office.answer("%7", {"n": 2, "label": "Yes, and don't ask again for rm commands"})
        self.assertTrue(ok)
        self.assertEqual(self.sent, [("send-keys", "-t", "%7", "2")])

    def test_a_click_on_a_changed_dialog_presses_nothing(self):
        self.assertFalse(self.office.answer("%7", {"n": 2, "label": "Some other label"}))
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
