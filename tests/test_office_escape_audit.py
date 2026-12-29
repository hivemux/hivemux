# coding: utf-8
"""Escape audit: data that reaches innerHTML on the team page goes through esc(). Browser check (adversarial strings, all tabs):
.hivemux/work/qa/pw/pw-xss.mjs and pw-xss2.mjs."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, unittest
OFFICE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "share", "office")
HTML = open(os.path.join(OFFICE, "team.html"), encoding="utf-8").read()


def _regex_ok(prev_word, prev):
    return prev == "" or prev in "(,=:[!&|?{};+-*%<>~^" or prev_word in ("return", "typeof", "case", "in", "of")

def text_node_expressions(js, base=0):
    """[(offset, raw expression source, nested template spans)] for every ${...} of every template literal in `js` whose text before it
    ends (outside expressions) with '>' i.e. sits in an HTML text node. Strings, regex literals, comments and nested templates are skipped
    by a small lexer, not matched by one regex."""
    found, n = [], len(js)

    def code(i, brace, spans):
        depth, prev, word = 0, "", ""
        while i < n:
            c = js[i]
            if c in "'\"":
                j = i + 1
                while j < n and js[j] != c:
                    j += 2 if js[j] == "\\" else 1
                i, prev, word = j + 1, c, ""
            elif c == "`":
                j = template(i + 1)
                spans.append((i, j))
                i, prev, word = j, "`", ""
            elif c == "/" and js[i + 1:i + 2] == "/":
                i = js.find("\n", i)
                i = n if i < 0 else i
            elif c == "/" and js[i + 1:i + 2] == "*":
                i = js.find("*/", i + 2)
                i = n if i < 0 else i + 2
            elif c == "/" and _regex_ok(word, prev):
                j, cls = i + 1, False
                while j < n and (cls or js[j] != "/"):
                    if js[j] == "\\":
                        j += 1
                    elif js[j] == "[":
                        cls = True
                    elif js[j] == "]":
                        cls = False
                    j += 1
                j += 1
                while j < n and js[j].isalpha():
                    j += 1
                i, prev, word = j, "/", ""
            elif c == "{":
                depth += 1
                i, prev, word = i + 1, c, ""
            elif c == "}":
                if brace and depth == 0:
                    return i
                depth -= 1
                i, prev, word = i + 1, c, ""
            elif c.isspace():
                i += 1
            else:
                if c.isalnum() or c in "_$":
                    word = (word if prev.isalnum() or prev in "_$" else "") + c
                else:
                    word = ""
                prev = c
                i += 1
        return i

    def template(i):
        last = ""
        while i < n:
            c = js[i]
            if c == "\\":
                i += 2
            elif c == "`":
                return i + 1
            elif c == "$" and js[i + 1:i + 2] == "{":
                spans = []
                end = code(i + 2, True, spans)
                if last == ">":
                    found.append((i + 2, js[i + 2:end], [(a - (i + 2), b - (i + 2)) for a, b in spans]))
                i = end + 1
            else:
                if c in "<>":
                    last = c
                i += 1
        return i

    code(0, False, [])
    return [(base + o, e, sp) for o, e, sp in found]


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
                   "x + q", "y + q", "n + 2 * q", "v", "encodeURIComponent(kpQr(p.qr))",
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
        "stuck && r ? `T` : ''",   # delivered rows: buttons with esc()'d attributes
        "rows.join('')",   # sentRows: every cell esc()'d
        "(k.devices || []).map(d => `T`).join('') || `T`",
        "[, , , ].map((x, i) => `T`).join('')",
        "[['on', '폰에 보이기', 'Show on phone'], ['off', '폰에서 숨기기', 'Hide from phone']].map(([v, ko, en]) => `T`).join('')",
        'cancel',
        'cta',
        'devs',
        "k.projects.map(p => `T`).join('')",
        'k.unknown ? :',
        'keeperInner()',
        "kpPlan(k.plan) ? `T` : ''",
        'main',
        'projs',
        'qr',
        'rects',
        'up ? :',
        'x',
        '!prov.advisors.includes(r.advisor || prov.advisors[0]) ? unused : r.advisor && !r.uses.advisor ? :',
        '(D.projects || []).reduce((n, p) => n + (p.turn || 0), 0)',
        "(S.drafts[k] || '').trim() ? `T` : ''",
        "(x => !x || x.st === 'failed' ? `T` : x.st === 'ready' ? `T` : `T`)(ansSend(ansKey(a)))",
        ".replace(/\\n/g, '<br>')",
        '/^(리드|lead)$/i.test(lead.name) ? :',
        "ANS.past ? rows + ansPastMore(hit) : ''",
        "D.projects.length ? : ''",
        "FILE_ICON[l.name.split('.').pop().toLowerCase()] || '📄'",
        'ICON[k]',
        'K(t.tokens)',
        'K(tok)',
        "LEVELS.map(([lv, ko, en]) => `T`).join('')",
        "MODES() ? `T` : ''",
        "MODE_NAMES.map(([k, ko, en]) => `T`).join('')",
        "Object.entries(models).sort((a, b) => b[1] - a[1]).map(([k, v]) => `T`).join(' · ')",
        "R.diets.filter(d => d.role in lane).map((d, j) => `T`).join('')",
        'R.diets.length',
        "R.handoffs.filter(h => h.from in lane && h.to in lane).map((h, j) => { const a = lane[h.from], b = lane[h.to], down = b > a, y1 = TOP + a * LANE + 15, y2 = TOP + b * LANE + 15, top = Math.min(y1, y2), hh = Math.abs(y2 - y1); return `T`; }).join('')",
        'R.handoffs.length',
        "R.handoffs.length > 6 ? '<br>…' : ''",
        "R.handoffs.map(h => `T`).join('')",
        "R.handoffs.slice(0, 6).map(h => `T`).join('<br>')",
        'R.outputs.length',
        "R.outputs.length ? `T` : ''",
        "R.outputs.slice().reverse().map(o => `T`).join('') || `T`",
        'R.summary ? :',
        "R.today ? `T` : ''",
        'R.waits.length',
        "R.waits.length ? `T` : ''",
        "R.waits.map(w => `T`).join('') || `T`",
        "S.adding ? `T` : ''",
        "S.ptab === 'mine' ? `T` : `T`",
        "S.table ? '' : `T`",
        'S.table ? :',
        'S.table ? `T` : `T`',
        "S.zoom < 10 ? S.zoom.toFixed(1).replace('.0', '') : Math.round(S.zoom)",
        "[0, 1, 2, 3].map(i => `T`).join('')",
        "[1, 2, 3, 4].map(i => `T`).join('')",
        "[['basic', '기본', 'Basics'], ['model', '모델', 'Model'], ['prompt', '지시문', 'Prompt']].map(([k, ko, en]) => `T`).join('')",
        "[['idea', , ], ['spec', , ], ['design', , ], ['code', , ]] .map(([v, a, b]) => choice('have', v, a, b, !!w.have[v])).join('')",
        "[['lead', '리드만', 'Lead only'], ['all', '모든 역할', 'Every role']].map(([k, ko, en]) => `T`).join('')",
        "[['local', 'HTML 파일', 'HTML files'], ['artifact', 'claude.ai', 'claude.ai']].map(([k, ko, en]) => `T`).join('')",
        "[['quality', , 4, ], ['balance', , 3, ], ['cost', , 2, ]] .map(([v, a, n, b]) => choice('prio', v, a, b, w.prio === v, `T`)).join('')",
        "[['webapp', , ], ['app', , ], ['both', , ], ['content', , ]].map(([v, a, b]) => choice('kind', v, a, b, w.kind === v)).join('')",
        "[r.commits.length || r.files.length ? `T` : , `T`, `T`, cpct(r.cache) !== null ? `T` : '', r.diets ? `T` : '', r.honey ? `T` : ''].filter(Boolean).join(' · ')",
        "act ? `T` : ''",
        'ago(r.since)',
        'ago(x.r.since)',
        "aiDiff(m.plan).map(([k, l, t]) => `T`).join('') || `T`",
        'aiText(m.text)',
        'ansAllBtn(false)',
        'ansAllBtn(true)',
        'ansCompose()',                              # Chat compose box: role ids go through esc(), the draft through esc()
        'ansFeed(its)',                              # day lines (esc), the unread line (numbers), rows (ansRow)
        "rs.map(r => `T`).join('')",                 # @role chips: esc(r.id)
        "ansUnread(a) ? `T` : ''",                   # the unread dot, no data
        "a.thread.length > 2 ? `T` : ''",                   # reply count and a time: numbers
        'ansAgo(a.at)',
        'ansDay(a.done_at)',
        "ansSend(ansKey(a)) ? `T` : ''",
        'big',
        'boardCards(b.text)',
        'body',
        'c',
        "c.slice().reverse().map(i => `T`).join('')",
        'cards',
        "cards.map(({ r, sts, state }) => `T`).join('')",
        "cin ? `T` : ''",
        'cnt(k)',
        "costly.length ? `T` : ''",
        "costly.map(t => `T`).join('')",
        "dd ? : ''",
        "dep && dep.releases ? deployCards(dep, t.stalls) : ''",
        'desc',
        'dpContents(r)',
        'dpTries(sts, r)',
        "draftOn(x.q) ? : ''",
        'em',
        "em ? `T` : ''",
        'en === undefined ? ko :',
        'extra',
        'goalCard(t)',
        'gp && gp.withdrawn ? :',
        "gp && gp.withdrawn ? `T` : ''",
        "hand.length > 6 ? `T` : ''",
        'hand.length ? `T` : guide',
        "hand.slice(0, 6).map(li).join('')",
        "hand.slice(6).map(li).join('')",
        'head',
        "held.length ? `T` : ''",
        "held.map(h => `T`).join('')",
        "here && S.ssh ? `T` : ''",
        "hist.length ? `T` : ''",
        "hist.map(x => `T`).join('')",
        'hm(R.end)',
        'hm(R.start)',
        'hm(h.at)',
        'hm(m.at)',
        'hm(o.at)',
        'hm(s.end)',
        'hm(s.start)',
        'hm(t)',
        'hm(t.at)',
        'hm(w.end)',
        'hm(w.start)',
        'hmDur(work)',
        'honey',
        "hours.map(t => `T`).join('')",
        'how ? `T` : `T`',
        "hub && hub.n ? : ''",
        'i + 1',
        "i.by ? `T` : ''",
        'icon(r.id, 40)',
        'inl((ul || ol)[1])',
        'inl(b[1])',
        'inl(h[2])',
        'inl(c)',
        "inl(r[k] || '')",
        "mdLite(buf.join('\\n'), base)",
        'inl(task[2])',
        'inl(m[3])',
        "buf.map(inl).join('<br>')",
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
        "last && !me ? `T` : ''",
        'lead ? :',
        'line',
        "links.map(l => { if (l.k === 'file') return `T`; let host = l.v; try { host = new URL(l.v).host; } catch (e) {} const here = /^(127\\.|localhost)/.test(host); return `T`; }).join('')",
        "list.map(([v, ko, en]) => `T`).join('')",
        "list.map(x => `T`).join('')",
        "lock ? '' : `T`",
        "long && !full ? `T` : ''",
        'm.added ? :',
        'm.applied ? :',
        "m.newrole ? aiRole(m, i) : ''",
        "m.plan ? `T` : ''",
        'mark(r)',
        'mdInline(qShort(o.text))',
        'mdLite(m.text)',
        "mdLite(p.b.join('\\n'))",
        'mdLite(qShort(pq.tail))',
        'mdLite(qShort(pq.text))',
        "mdLite(r.notes.full || '')",
        'mdLite(x.pq.body)',
        'me ? `T` : `T`',
        'modelsLine(p.roles)',
        'modelsLine(t.roles)',
        "n ? `T` : ''",
        'n ? `T` : `T`',
        'na',
        'nq',
        "narrow ? '' : ' <kbd>⇧E</kbd>'",
        'o.new ? :',
        "o.rec ? `T` : ''",
        'orgChart(t)',
        'phoneInner()',
        'phoneRow()',
        "[['on', '폰에 보이기', 'Show on phone'], ['off', '폰에서 숨기기', 'Hide from phone']].map(([k, ko, en]) => `T`).join('')",
        "p.early.length ? `T` : ''",
        "p.h ? `T` : ''",
        "p.mac ? '\\u21c4 ' + + ' \\u00b7 ' : ''",
        "p.mac ? '⇄ ' + + ' · ' : ''",
        'p.mac ? :',
        "p.roles.map(r => `T`).join('')",
        "p.shown.map((m, i) => ansMsg(a, m, i === p.shown.length - 1)).join('')",
        "p.shown.map((m, i) => ansMsg(a, m, i === p.shown.length - 1, true)).join('')",
        "p.team ? ' \\u00b7 ' + : ''",
        "p.team ? ' · ' + : ''",
        "pn ? ' ' + : ''",
        "pq.opts.length ? `T` : ''",
        "pq.opts.map(o => `T`).join('')",
        "pq.tail ? `T` : ''",
        "pre ? `T` : ''",
        "prov.models.includes(r.model) ? { fable: , opus: , sonnet: , haiku: }[r.model] || '' : unused",
        'qLinkChips(links)',
        'qLinkChips(qLinks(x.pq.body))',
        "r && r.pane ? `T` : ''",
        'r.ctx ? `T` : line',
        'r.dieting && DIETING[r.dieting] ? :',
        "r.dieting ? '' : `T`",
        "r.items && r.items.length ? `T` : ''",
        "r.items.map(i => `T`).join('')",
        "r.lead ? `T` : ''",
        "r.level ? '' : `T`",
        "r.note ? `T` : ''",
        "r.owns ? `T` : ''",
        "r.pane ? `T` : ''",
        "r.readonly ? ' · ' + : ''",
        "r.readonly ? `T` : ''",
        "r.running && !r.dieting && r.diet.how !== 'off' ? `T` : ''",
        "r.running && S.edited[r.id] ? `T` : ''",
        'r.running ? `T` : `T`',
        'r.subagents && !r.uses.subagents ? unused :',
        "r.why ? `T` : ''",
        "r.work ? hmDur(r.work) : '–'",
        "r.worktree ? ' · ' + : ''",
        "r.worktree ? `T` : ''",
        'refBlock',
        "rm.length ? `T` : ''",
        "roles.flatMap(r => r.segs.map((s, j) => `T`)).join('')",
        "roles.flatMap(r => r.segs.map(s => `T`)).join('') || `T`",
        "roles.length ? `T` : ''",
        "roles.map((r, i) => `T`).join('')",
        "roles.map(r => `T`).join('')",
        "routes.map(x => `T`).join('') || `T`",
        "running && off ? `T` : ''",
        "s && s.st !== 'ready' && s.st !== 'failed' ? `T` : ''",
        's ? :',
        "s.kind === 'run' ? :",
        "s.st === 'done' ? `T` : ''",
        "s.st === 'ready' ? `T` : ''",
        "s.st === 'sent' && Date.now() - s.at > STUCK_MS && r ? `T` : ''",
        "s.st === 'sent' ? `T` : ''",
        "sec('h-byrole', )",
        "sec('h-day', )",
        "seg('aall', S.ascope === 'all', )",
        "seg('advisor', [['', '없음', 'None'], ...[...new Set([...prov.advisors, ...(r.advisor ? [r.advisor] : [])])].map(x => [x, x])], r.advisor, )",
        "seg('aone', S.ascope !== 'all', )",
        "seg('aopen', !S.apast, )",
        "seg('apast', S.apast, )",
        "seg('diet', DIETS, r.diet.how, )",
        "seg('effort', EFFORTS.map(x => [x, x]), r.effort, )",
        "seg('kind', KINDS, r.kind, )",
        "seg('model', [...new Set([...prov.models, r.model])].map(x => [x, x]), r.model, )",
        "seg('subagents', [['', '역할과 같게', 'Same as role'], ...[...new Set([...prov.subagents, ...(r.subagents ? [r.subagents] : [])])].map(x => [x, x])], r.subagents, )",
        "sel ? ansThread(sel, its) : ''",
        'sendRow(t, x)',
        'sent',
        'since(r)',
        "small ? '' : `T`",
        "staleDeploy(r, state) ? `T` : ''",
        "starters.length ? `T` : ''",
        "starters.map((s, i) => `T`).join('')",
        'stateTag(r)',
        "step === 1 ? 1 : '✓'",
        "stl(r) ? stalled(stl(r)) : ''",
        'story',
        "sts.map(x => `T`).join('')",
        'sub',
        't',
        't.builtin ? :',
        "t.description ? `T` : ''",
        't.flow.map(id => { const r = t.roles.find(x => x.id === id) || { name: id }; return `T`; }).join(\'<i aria-hidden="true">→</i>\')',
        "t.pages ? `T` : ''",
        'title',
        'titles[w.step]',
        "tn ? `T` : ''",
        'top && top.work ? :',
        "value !== undefined ? `T` : ''",
        "w.checked ? `T` : ''",
        "w.line ? `T` : ''",
        "w.on ? `T` : ''",
        'w.step + 1',
        'w.step < 3 ? `T` : `T`',
        'w.step === 2 ? :',
        "wait ? '' : `T`",
        "wait ? `T` : ''",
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
        "x.ghost ? '' : `T`",
        "x.ghost || qChecking(q) ? '' : `T`",
        "x.gone ? '' : !s || s.st === 'failed' ? `T` : s.st === 'ready' ? `T` : ''",
        'x.n',
        "x.nof && x.st !== 'done' ? ' ' + : ''",
        "x.pos ? `T` : ''",
        'x.pq.withdrawn ? :',
        "x.pq.withdrawn ? `T` : ''",
        "x.r.pane ? `T` : ''",
        "x.r.since ? `T` : ''",
        "x.st === 'run' && x.w < 1 ? `T` : ''",
        "x.who ? `T` : ''",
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
        """(line, expression) of every ${...} in a text node of a template literal in the page's scripts that is not REVIEWED.
        A nested template inside an expression is read as `T`: its own ${...} are looked at on their own."""
        bad = []
        for m in re.finditer(r'<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>', html, re.S):
            for off, e, spans in text_node_expressions(m.group(1), m.start(1)):
                for a, b in sorted(spans, reverse=True):
                    e = e[:a] + "`T`" + e[b:]
                e = re.sub(r"\s+", " ", self._strip_safe(e.strip())).strip()
                if e not in self.REVIEWED:
                    bad.append((html.count("\n", 0, off) + 1, e[:80]))
        return bad

    def test_every_expression_in_text_nodes_is_reviewed(self):
        self.assertEqual(self.unreviewed_text_expressions(HTML), [])

    def test_the_text_guard_catches_a_ternary_and_a_two_line_node(self):
        planted = HTML + "\n<script>const z = `<i>${ok ? r.name : ''}</i>\n<b>\n${r.name}</b>`;</script>"
        self.assertEqual([e for _, e in self.unreviewed_text_expressions(planted)], ["ok ? r.name : ''", "r.name"])

    def test_the_text_guard_sees_arrows_comparisons_and_nested_templates(self):
        for code, left in (("<i>${xs.map(x => x.name).join('')}</i>", "xs.map(x => x.name).join('')"),
                           ("<i>${n > 0 ? r.name : ''}</i>", "n > 0 ? r.name : ''"),
                           ("<i>${a ? `<b>${r.name}</b>` : ''}</i>", "r.name")):
            bad = self.unreviewed_text_expressions(HTML + "\n<script>const z = `" + code + "`;</script>")
            self.assertIn(left, [e for _, e in bad], code)

    def test_the_scanner_skips_strings_regexes_and_comments(self):
        js = "const a = '`${x}`'; const b = /`([^`]+)`/g; /* `<i>${y}</i>` */ // `<i>${w}</i>`\nconst c = `<i>${q}</i>`;"
        self.assertEqual([e for _, e, _ in text_node_expressions(js)], ["q"])

    def test_fixed_sites_are_escaped(self):
        for s in ('class="dst ${esc(x.st)}"', 'data-since="${esc(r.since)}"', 'data-since="${esc(x.r.since)}"',
                  'data-id="${esc(r.id)}"', 'data-i="${esc(q.i)}"', 'data-v="${esc(o.k)}"',
                  '${esc(flags(r))}', '${esc(flags(o))} → ${esc(flags(r))}', '${esc(plan.diet_at)}K'):
            self.assertIn(s, HTML)


if __name__ == "__main__":
    unittest.main()
