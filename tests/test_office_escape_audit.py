# coding: utf-8
"""Escape audit: data that reaches innerHTML on the team page goes through esc(). Browser check (adversarial strings, all tabs):
.hivemux/work/qa/pw/pw-xss.mjs and pw-xss2.mjs."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, unittest
OFFICE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "share", "office")
HTML = open(os.path.join(OFFICE, "team.html"), encoding="utf-8").read()


class EscapeAudit(unittest.TestCase):
    def test_no_raw_data_in_attributes_or_classes(self):
        # an attribute or class value interpolated straight from data (not wrapped in esc())
        raw = re.findall(r'(?:data-(?:id|i|since)|class)="[^"`]*\$\{(?!esc\()[A-Za-z_.]*\b(?:id|i|since|pos)\}', HTML)
        self.assertEqual(raw, [])

    def test_fixed_sites_are_escaped(self):
        for s in ('class="dst ${esc(x.st)}"', 'data-since="${esc(r.since)}"', 'data-since="${esc(x.r.since)}"',
                  'data-id="${esc(r.id)}"', 'data-i="${esc(q.i)}"', 'data-v="${esc(o.k)}"',
                  '${esc(flags(r))}', '${esc(flags(o))} → ${esc(flags(r))}', '${esc(plan.diet_at)}K'):
            self.assertIn(s, HTML)


if __name__ == "__main__":
    unittest.main()
