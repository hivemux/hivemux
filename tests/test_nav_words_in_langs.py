import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json
import os
import re
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OFFICE = os.path.join(ROOT, "share", "office")
LANG = os.path.join(ROOT, "share", "lang")


class NavWordsInLangs(unittest.TestCase):
    def test_every_nav_word_has_a_line_in_every_language(self):
        words = set()
        for f in ("building.html", "team.html", "artifacts.html", "ext.html"):
            s = open(os.path.join(OFFICE, f), encoding="utf-8").read()
            nav = re.search(r'<nav class="seg nav".*?</nav>', s, re.S)
            self.assertTrue(nav, f)
            found = re.findall(r'data-t="[^"|]*\|([^"]+)"', nav.group(0))
            self.assertEqual(found[0], "Hive", f)      # the first tab is the Hive on every page
            words.update(found)
        self.assertTrue({"Hive", "Team", "Docs"} <= words, words)
        langs = [f for f in os.listdir(LANG) if f.endswith(".json")]
        self.assertTrue(langs)
        for f in langs:
            table = json.load(open(os.path.join(LANG, f), encoding="utf-8"))
            for w in sorted(words):
                self.assertTrue(table.get(w), "%s has no line for nav word %r" % (f, w))


if __name__ == "__main__":
    unittest.main()
