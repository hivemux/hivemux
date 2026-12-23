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

    def test_every_attribute_interpolation_is_escaped(self):
        # any ${...} inside a quoted attribute value must be esc()/tr()/CSS.escape(), a number/boolean/literal-ternary
        # expression, or one of the reviewed numeric expressions below. A new unescaped data value fails here.
        lit = r"""(?:'[\w -]*'|"[\w -]*")"""
        ok = re.compile(r'^(?:esc|tr|CSS\.escape)\(|^[ij]$|^.+\?\s*' + lit + r'\s*:\s*' + lit + r'$|(?:===|!==|[<>]=?)[^?]*$|Math\.|\.length|S\.zoom|^X\(|^top$|^hh$', re.S)
        numeric = {"size", "SEND_MS", "Date.now() - s.at", "Date.now() - x.at", "on", "S.table", "!t.mode",
                   "new Date(h.at * 1000).toISOString()", "TOP + i * LANE", "TOP + lane[r.id] * LANE",
                   "TOP + lane[d.role] * LANE + 7", "down ? -4 : hh - 4", "x.n / maxN * 100", "r.work / maxW * 100",
                   "s.kind === 'run' ? 'background:var(--run)' : 'background:repeating-linear-gradient(90deg, var(--muted) 0 3px, transparent 3px 6px);opacity:.7'"}
        bad = []
        for m in re.finditer(r'\b([a-zA-Z-]+)="([^"\n`]*\$\{[^"\n`]*)"', HTML):
            for e in re.findall(r'\$\{((?:[^{}]|\{[^{}]*\})*)\}', m.group(2)):
                e = e.strip()
                if e in numeric or ok.search(e) or re.search(r"\? tr\(.*: tr\(", e) or e.startswith("(t.notify"):
                    continue
                bad.append((HTML.count("\n", 0, m.start()) + 1, m.group(1), e))
        self.assertEqual(bad, [])

    def test_no_bare_data_in_text_nodes(self):
        # text between tags: a bare `${a.b}` member value (like r.model) must go through esc(); numbers are listed
        numeric = {"x.n"}
        bad = []
        for m in re.finditer(r'>([^<>`\n]*\$\{[^<>`\n]*)<', HTML):
            for e in re.findall(r'\$\{((?:[^{}]|\{[^{}]*\})*)\}', m.group(1)):
                e = e.strip()
                if re.fullmatch(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+', e) and not e.endswith(".length") and e not in numeric:
                    bad.append((HTML.count("\n", 0, m.start()) + 1, e))
        self.assertEqual(bad, [])

    def test_fixed_sites_are_escaped(self):
        for s in ('class="dst ${esc(x.st)}"', 'data-since="${esc(r.since)}"', 'data-since="${esc(x.r.since)}"',
                  'data-id="${esc(r.id)}"', 'data-i="${esc(q.i)}"', 'data-v="${esc(o.k)}"',
                  '${esc(flags(r))}', '${esc(flags(o))} → ${esc(flags(r))}', '${esc(plan.diet_at)}K'):
            self.assertIn(s, HTML)


if __name__ == "__main__":
    unittest.main()
