"""The Answers tab (canvas project-1219 TA9-11): its own tab and rail entry, answers out of My turn, past answers with reopen,
the narrow thread view. Reads the page files; tests/test_team_answers.py covers the data."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
read = lambda *p: open(os.path.join(ROOT, *p), encoding="utf-8").read()


class AnswersTab(unittest.TestCase):
    def setUp(self):
        self.html, self.shell, self.css = read("share", "office", "team.html"), read("share", "office", "shell.js"), read("share", "office", "design.css")

    def test_its_own_tab_after_my_turn(self):
        self.assertIn("const TABS = ['turn', 'answers', 'status', 'board', 'setup', 'report'];", self.html)
        self.assertIn('id="tab-answers" data-tab="answers"', self.html)
        self.assertIn("else if (S.tab === 'answers') renderAnswers(m);", self.html)

    def test_answers_left_my_turn(self):
        kinds = re.search(r"const TKINDS = (\[.*?\]);", self.html).group(1)
        self.assertNotIn("'reply'", kinds)
        turn = self.html[self.html.index("function turnItems(t)"):self.html.index("const TCHIP")]
        self.assertNotIn("replies", turn)
        forme = self.html[self.html.index("function forMe(t)"):]
        self.assertNotIn("replies", forme[:forme.index("return out")])
        self.assertNotIn("data-act=\"rdoneall\"", self.html)

    def test_rail_entry_and_narrow_badge(self):
        self.assertIn("ans.className = 'hm-turnbtn ans'", self.shell)
        self.assertIn("nb.className = 'nb blue'", self.shell)
        self.assertIn(".hm-turnbtn.ans {", self.css)
        self.assertIn(".rail nav.seg.nav .nb.blue {", self.css)

    def test_actions_go_to_the_rows_own_project(self):
        for act in ("/team/reply/ask", "/team/reply/done", "/team/reply/reopen"):
            self.assertRegex(self.html, re.escape(f"post('{act}', {{ ...ansWho(a)"))
        self.assertIn('action == "reply/reopen"', read("bin", "hivemux-office"))

    def test_past_and_empty_views(self):
        for s in ("지난 채팅에서 찾기 (역할, 내용, 파일 이름)", "남은 채팅이 없습니다", "다시 열기", "앞선 대화 ${p.early.length}개 보기"):
            self.assertIn(s, self.html)

    def test_narrow_thread_fills_the_screen(self):
        narrow = self.css[self.css.index("/* ── narrow screens (TA8"):]
        self.assertIn("html.ans-thread .hdr", narrow)
        self.assertIn(".answ .a-mview { display: flex; flex-direction: column; height: calc(100dvh - 64px); }", narrow)

    def test_my_turn_past_is_answered_questions(self):
        past = self.html[self.html.index("function pastItems(t)"):self.html.index("function turnItems(t)")]
        self.assertIn("pq.head != null", past)                  # an older Mac's reply rows are left out
        self.assertNotIn("rp.thread", past)
        self.assertIn("mdLite(x.pq.body)", self.html)

    def test_past_has_no_send_bar_or_keys_qa_12_19(self):
        self.assertIn("$('#b-bar').hidden = !(qs.length || sv.length) || S.tkind === 'past';", self.html)
        self.assertIn("keys.hidden = S.tkind === 'past'", self.html)

    def test_ask_more_sends_once_qa_12_19(self):
        self.assertIn("if (!e.repeat) ansAsk(ta.dataset.a)", self.html)
        ask = self.html[self.html.index("function ansAsk(k)"):self.html.index("function ansUndo")]
        self.assertIn("cur && cur.st !== 'failed'", ask)   # one send per thread until it failed

    def test_leaving_answers_shows_the_tabs_again_qa_12_19(self):
        tab = self.html[self.html.index("function setTab(tab)"):self.html.index("function setTab(tab)") + 400]
        self.assertIn("classList.remove('ans-thread')", tab)


class TabName(unittest.TestCase):
    """The tab is called 채팅 / Chat on every screen that names it; ids stay (tab-answers, replies)"""
    FILES = [("share", "office", "team.html"), ("share", "office", "shell.js"), ("bin", "hivemux-team")]

    def test_no_screen_text_still_says_the_old_name(self):
        for f in self.FILES:
            for line in read(*f).splitlines():
                if re.match(r"\s*(//|#|/\*)", line):
                    continue                                    # comments are not screen text
                self.assertNotRegex(line, r"(tr\(|data-t=|ai\()[^\n]*(내 질문의 답|Answers tab|'Answers'|\"Answers\"|in Answers)", f)

    def test_the_names(self):
        h = read("share", "office", "team.html")
        self.assertIn('id="tab-answers" data-tab="answers" aria-controls="main" data-t="채팅|Chat">채팅</button>', h)
        self.assertIn("tr('채팅', 'Chat') + (na", h)
        self.assertIn("tr(`채팅 목록으로, 열린 채팅 ${its.length}개`, `Back to chats, ${its.length} open`)", h)
        self.assertIn("${tr('채팅', 'Chat')}<em>${its.length}</em>", h)
        self.assertIn("tr('열린 채팅 목록', 'Open chats')", h)
        self.assertIn("tr('남은 채팅이 없습니다', 'No chats left')", h)
        self.assertIn("tr('채팅', 'Chat')", read("share", "office", "shell.js"))
        self.assertIn("Chat tab", read("bin", "hivemux-team"))


class MarkAllDone(unittest.TestCase):
    """The list carries its own "mark all done": wide and narrow, no confirm, the same reply/done path as one answer"""
    def setUp(self):
        self.html = read("share", "office", "team.html")

    def test_the_button_sits_in_the_list_in_both_layouts(self):
        live = self.html[self.html.index("function ansLive(t)"):self.html.index("function ansEmptyHtml")]
        self.assertEqual(live.count('class="alist"'.replace('class="alist"', 'card alist')), 2)
        self.assertIn('<div class="alhead"><span class="who">${head}</span>${ansAllBtn(true)}</div><div class="al">', live)       # narrow list
        self.assertIn("<span class=\"who\">${head}</span>${ansAllBtn(false)}", live)     # wide list
        self.assertNotIn("its.length > 1 && !narrow", live)                                      # no longer hidden at 390

    def test_it_marks_every_open_answer_without_asking(self):
        act = re.search(r"adoneall: \(\) => \{.*?\},\n", self.html).group(0)
        self.assertIn("ansOpen(team() || {})", act)
        self.assertIn("ansDone(its)", act)
        self.assertNotIn("ask(", act)
        done = self.html[self.html.index("async function ansDone("):]
        done = done[:done.index("\n}\n")]
        self.assertIn("list.map(a => post('/team/reply/done'", done)    # the path of one answer, once per answer


class ChatList(unittest.TestCase):
    """The Chat tab as a chat: oldest thread first, opens at the first unread, a compose box that starts a new thread, 390 and 1280"""
    def setUp(self):
        self.html = read("share", "office", "team.html")

    def test_thread_pane_fits_beside_the_list_at_1280(self):
        # 400 list + 24 gap + thread basis must stay under the 936px a 1280 window leaves, else the thread wraps below
        css = read("share", "office", "design.css")
        import re
        basis = int(re.search(r"\.answ \.athread \{ flex: 1 1 (\d+)px", css).group(1))
        self.assertLessEqual(400 + 24 + basis, 936)

    def test_opening_a_thread_updates_the_sources_and_the_redraw_key(self):
        i = self.html.index("function ansSeen(a)")
        body = self.html[i:i + 700]
        self.assertIn("(team() || {}).replies", body)      # the copy ansHere makes is not the only one marked
        self.assertIn("S.akey = null", body)
        self.assertIn("ansUnread(a) ? 1 : 0", self.html)   # unread state is part of the redraw key

    def test_keys_live_after_a_click_moved_focus_to_the_body(self):
        # a redraw removes the clicked row, focus falls to <body>: J/K must still step (QA 12-28)
        self.assertIn("m.onkeydown = ansKeys;", self.html)
        self.assertIn("e.target === document.body", self.html)
        self.assertIn("ansKeys(e)", self.html)

    def test_a_detail_below_the_fold_is_brought_up_and_send_sticks(self):
        # shared sdReveal (My turn, Answers, Config) pulls up a detail that hangs below the viewport; the reply box sticks to the thread's bottom
        self.assertIn("r.bottom > innerHeight", self.html)
        self.assertIn(".answ .athread:not(.sd-stacked) .cmp { position: sticky;", read("share", "office", "design.css"))

    def test_picking_a_shorter_detail_keeps_the_scroll_place(self):
        # a shorter page cut the scroll back and the list jumped (QA 12-28): the pick's scroll is kept
        self.assertIn("pickY = scrollY", self.html)
        self.assertIn("scrollTo(0, y0)", self.html)
        # the kept height goes on the app frame too, else an empty band showed under the sidebar (QA 12-28)
        self.assertIn("querySelector('.hm-frame')", self.html)
        self.assertNotIn("de.style.minHeight", self.html)

    def test_the_frame_is_redrawn_when_the_page_sets_its_language(self):
        # the page sets <html lang> after the frame (밝게/어둡게, 더보기) is built
        js = read("share", "office", "shell.js")
        self.assertIn("new MutationObserver", js)
        self.assertIn("attributeFilter: ['lang']", js)
        self.assertIn("dispatchEvent(new Event('hm-lang'))", js)

    def test_a_bare_at_role_is_not_sent(self):
        self.assertIn("/^@[\\w-]+$/.test(text)", self.html)

    def test_rows_do_not_shrink_in_the_scrolling_list(self):
        # flex children of the capped list must keep their height, else rows overlap at 390
        css = read("share", "office", "design.css")
        self.assertIn(".answ .alist .al > * { flex: none; }", css)

    def run_js(self, body):
        import json, shutil, subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("no node")
        h = self.html
        pre = h[h.index("const ansFirst ="):h.index("function ansAgo")]
        pre += h[h.index("const ansRoot ="):h.index("function ansDayLabel")]
        pre += h[h.index("function ansDayLabel"):h.index("// opening a thread marks")]
        pre += h[h.index("function ansFeed"):h.index("// the compose box")]
        js = ("const S = { ascope: 'one' }, ANS = {}; const tr = (ko, en) => en; const esc = x => String(x);\n"
              "const ansHere = t => t.replies; const hm = x => 'hm'; const ansKey = a => a.id;\n"
              "const ansRow = a => `<row ${a.id}${ansUnread(a) ? ' U' : ''}>`;\n" + pre + "\n" + body)
        r = subprocess.run([node, "-e", js], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_three_read_two_unread_opens_at_the_oldest_unread_and_the_divider_sits_before_it(self):
        out = self.run_js("""
const now = Math.floor(Date.now() / 1000), mk = (id, at, seen, last) => ({ id, at, seen_at: seen, thread: [{ who: 'user', text: 'q' + id, at }, { who: 'role', text: 'a', at: at + 1 }, ...(last ? [{ who: 'user', text: 'more', at: at + 2 }] : [])] });
const t = { replies: [mk('e', now - 50, 0), mk('a', now - 500, now), mk('b', now - 400, now), mk('c', now - 300, now), mk('d', now - 100, 0), mk('w', now - 10, 0, true)] };
const its = ansOpen(t), first = its.find(ansUnread);
console.log(JSON.stringify({ order: its.map(a => a.id), first: first.id, unread: its.filter(ansUnread).map(a => a.id), feed: ansFeed(its) }));""")
        self.assertEqual(out["order"], ["a", "b", "c", "d", "e", "w"])     # oldest first, by the first message
        self.assertEqual((out["first"], out["unread"]), ("d", ["d", "e"]))   # the thread waiting on the role is not unread
        feed = out["feed"]
        self.assertEqual(feed.count('id="a-unr"'), 1)
        self.assertIn("2 unread", feed)
        self.assertLess(feed.index("<row c>"), feed.index('id="a-unr"'))
        self.assertLess(feed.index('id="a-unr"'), feed.index("<row d U>"))
        self.assertEqual(feed.count("<row "), 6)    # one row for each thread, replies stay inside the thread

    def test_a_reply_in_a_thread_does_not_make_a_row_and_the_row_counts_replies(self):
        row = self.html[self.html.index("function ansRow(a)"):self.html.index("// one message:")]
        self.assertIn("a.thread.length - 2", row)
        self.assertIn("답글 ${a.thread.length - 2} · 마지막", row)
        self.assertIn("ansUnread(a)", row)

    def test_opening_a_thread_marks_it_seen_through_the_server(self):
        self.assertIn("post('/team/reply/seen', { ...ansWho(a), id: a.id })", self.html)
        self.assertIn("ansSeen(ansFind(S.asel));", self.html)       # a click on a row
        step = self.html[self.html.index("function ansStep"):self.html.index("// the list's own button")]
        self.assertIn("ansSeen(n)", step)                            # J / K

    def test_the_tab_opens_scrolled_to_the_first_unread_in_both_layouts(self):
        scr = self.html[self.html.index("function ansScroll()"):self.html.index("// one message:") if False else self.html.index("function ansRow(a)")]
        self.assertIn("u.getBoundingClientRect().top - al.getBoundingClientRect().top", scr)            # wide: the list scrolls
        self.assertIn("u.scrollIntoView({ block: 'start' })", scr)  # 390: the page scrolls
        self.assertIn("S.akey = null; S.ascroll = true;", self.html)  # set when the tab is drawn, not on every poll
        live = self.html[self.html.index("function ansLive(t)"):self.html.index("function ansRefocus")]
        self.assertIn("its.find(ansUnread) || its[its.length - 1]", live)
        self.assertEqual(live.count("ansScroll()"), 2)

    def test_compose_box_is_in_both_layouts_and_posts_a_new_root_to_the_project_in_view(self):
        live = self.html[self.html.index("function ansLive(t)"):self.html.index("function ansRefocus")]
        self.assertEqual(live.count("${ansCompose()}"), 3)           # wide, narrow, and the empty list
        send = self.html[self.html.index("async function ansNew()"):self.html.index("function ansEmptyHtml") if False else self.html.index("// the compose box") + 3000]
        self.assertIn("post('/team/reply/new', { ...P(), text })", send)
        self.assertIn("data-act=\"anew\"", self.html)
        self.assertIn("e.target.id === 'a-new' && e.key === 'Enter' && (e.metaKey || e.ctrlKey)", self.html)
        self.assertIn("arole: b =>", self.html)                      # @role chips

    def test_office_and_seam_route_the_two_actions(self):
        office = read("bin", "hivemux-office")
        self.assertIn('action == "reply/new"', office)
        self.assertIn("teams.reply_new, project, req.get(\"text\")", office)
        self.assertIn('action == "reply/seen"', office)


if __name__ == "__main__":
    unittest.main()
