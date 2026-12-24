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

    # Text between tags, any shape (name, call, ternary, index, ||, over several lines): after esc(...) / tr(...) calls are taken out,
    # what is left must be one of these reviewed expressions: a number, a fixed word or table, a pre-escaped string, or HTML built by a
    # helper whose own interpolations these tests check. A new or changed expression fails until someone has read where it comes from.
    REVIEWED = {
        '',
        '!prov.advisors.includes(r.advisor || prov.advisors[0]) ? unused : r.advisor && !r.uses.advisor ? :',
        "ANS.past ? rows + ansPastMore(hit) : ''",
        "D.projects.length ? : ''",
        "FILE_ICON[l.name.split('.').pop().toLowerCase()] || '📄'",
        'ICON[k]',
        'K(t.tokens)',
        'K(tok)',
        'R.diets.length',
        'R.handoffs.length',
        'R.outputs.length',
        'R.summary ? :',
        'R.waits.length',
        'S.table ? :',
        'ago(r.since)',
        'ago(x.r.since)',
        'aiText(m.text)',
        'ansAgo(a.at)',
        'ansDay(a.done_at)',
        'ansMd(m.text)',
        'big',
        'boardCards(b.text)',
        'body',
        'c',
        'cards',
        'cnt(k)',
        'desc',
        "draftOn(x.q) ? : ''",
        'em',
        'en === undefined ? ko :',
        'extra',
        'goalCard(t)',
        'gp && gp.withdrawn ? :',
        "hand.slice(0, 6).map(li).join('')",
        "hand.slice(6).map(li).join('')",
        'head',
        'hm(h.at)',
        'hm(m.at)',
        'hm(o.at)',
        'hm(s.end)',
        'hm(s.start)',
        'hm(t)',
        'hmDur(work)',
        'honey',
        'i + 1',
        'icon(r.id, 40)',
        'inl((ul || ol)[1])',
        'inl(b[1])',
        'inl(h[1])',
        'inl(l)',
        'inline(line)',
        'inline(x)',
        'itemDetail(t, x)',
        'its.indexOf(a) + 1',
        'its.length',
        "its.map(ansRow).join('')",
        'l',
        "l.map(esc).join(' · ')",
        'label',
        'line',
        'm.added ? :',
        'm.applied ? :',
        'mark(r)',
        'mdInline(qShort(o.text))',
        'mdLite(m.text)',
        "mdLite(p.b.join('\\n'))",
        'mdLite(qShort(pq.tail))',
        'mdLite(qShort(pq.text))',
        "mdLite(r.notes.full || '')",
        'mdLite(x.pq.body)',
        'modelsLine(p.roles)',
        'modelsLine(t.roles)',
        'na',
        'nq',
        'o.new ? :',
        'orgChart(t)',
        "p.mac ? '\\u21c4 ' + + ' \\u00b7 ' : ''",
        "p.mac ? '⇄ ' + + ' · ' : ''",
        'p.mac ? :',
        "p.team ? ' \\u00b7 ' + : ''",
        "p.team ? ' · ' + : ''",
        "prov.models.includes(r.model) ? { fable: , opus: , sonnet: , haiku: }[r.model] || '' : unused",
        'qLinkChips(qLinks(x.pq.body))',
        "r.readonly ? ' · ' + : ''",
        'r.subagents && !r.uses.subagents ? unused :',
        "r.work ? hmDur(r.work) : '–'",
        "r.worktree ? ' · ' + : ''",
        'refBlock',
        's ? :',
        "s.kind === 'run' ? :",
        "sec('h-byrole', )",
        "sec('h-day', )",
        "seg('diet', DIETS, r.diet.how, )",
        "seg('kind', KINDS, r.kind, )",
        "sel ? ansThread(sel, its) : ''",
        'sendRow(t, x)',
        'since(r)',
        'stateTag(r)',
        "step === 1 ? 1 : '✓'",
        'story',
        'sub',
        't',
        't.builtin ? :',
        'titles[w.step]',
        'w.step + 1',
        'w.step === 2 ? :',
        'waiting ? :',
        'when(h.at)',
        'when(m.at)',
        'when(r.at)',
        'when(r.notes.at)',
        'when(x.at)',
        'where',
        'word(LEVELS, r.level)',
        "ws.map(li).join('')",
        'x ? :',
        "x.at ? ' · ' + when(x.at) : ''",
        'x.n',
        "x.nof && x.st !== 'done' ? ' ' + : ''",
        'x.pq.withdrawn ? :',
        "|| '—'",
    }

    @staticmethod
    def _strip_safe(e):
        # drop every esc(...) / tr(...) call with its arguments: what is inside is escaped or a fixed word
        while True:
            m = re.search(r'\b(?:esc|tr)\(', e)
            if not m:
                return e
            i, d = m.end(), 1
            while i < len(e) and d:
                d += (e[i] == '(') - (e[i] == ')')
                i += 1
            e = e[:m.start()] + e[i:]

    def unreviewed_text_expressions(self, html):
        bad = []
        for m in re.finditer(r'>([^<>`]*\$\{[^<>`]*)<', html):
            for e in re.findall(r'\$\{((?:[^{}]|\{[^{}]*\})*)\}', m.group(1)):
                e = re.sub(r"\s+", " ", self._strip_safe(e.strip())).strip()
                if e not in self.REVIEWED:
                    bad.append((html.count("\n", 0, m.start()) + 1, e[:80]))
        return bad

    def test_every_expression_in_text_nodes_is_reviewed(self):
        self.assertEqual(self.unreviewed_text_expressions(HTML), [])

    def test_the_text_guard_catches_a_ternary_and_a_two_line_node(self):
        planted = HTML + "\n<i>${ok ? r.name : ''}</i>\n<b>\n${r.name}</b>"
        self.assertEqual([e for _, e in self.unreviewed_text_expressions(planted)], ["ok ? r.name : ''", "r.name"])

    def test_fixed_sites_are_escaped(self):
        for s in ('class="dst ${esc(x.st)}"', 'data-since="${esc(r.since)}"', 'data-since="${esc(x.r.since)}"',
                  'data-id="${esc(r.id)}"', 'data-i="${esc(q.i)}"', 'data-v="${esc(o.k)}"',
                  '${esc(flags(r))}', '${esc(flags(o))} → ${esc(flags(r))}', '${esc(plan.diet_at)}K'):
            self.assertIn(s, HTML)


if __name__ == "__main__":
    unittest.main()
