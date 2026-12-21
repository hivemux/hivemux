"""A record written for Claude in English is not shown raw to a person whose screen is in another language."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bin"))
import hivemux_i18n as i


class ForScreenTest(unittest.TestCase):
    def test_english_record_keeps_only_shared_parts(self):
        self.assertEqual(i.for_screen("dev301 live: check list", "ko"), "dev301")
        self.assertEqual(i.for_screen("Done: fix map zoom — /x/t94/drag.mjs", "ko"), "drag.mjs")
        self.assertEqual(i.for_screen("please review PR #382 in worktrees/t82", "de"), "#382 · t82")
        self.assertEqual(i.for_screen("go on", "ko"), "")

    def test_text_in_the_screens_language_is_as_is(self):
        self.assertEqual(i.for_screen("결과는 docs/a.md 에", "ko"), "결과는 docs/a.md 에")
        self.assertEqual(i.for_screen("Recherche du T12 terminée", "fr"), "Recherche du T12 terminée")
        self.assertEqual(i.for_screen("dev301 live: check list", "en"), "dev301 live: check list")


if __name__ == "__main__":
    unittest.main()
