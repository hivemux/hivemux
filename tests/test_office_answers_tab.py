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
        for s in ("지난 대화에서 찾기 (역할, 내용, 파일 이름)", "남은 대화가 없습니다", "다시 열기", "앞선 대화 ${p.early.length}개 보기"):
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
    """The tab is called 대화 / Conversations on every screen that names it; ids stay (tab-answers, replies)"""
    FILES = [("share", "office", "team.html"), ("share", "office", "shell.js"), ("bin", "hivemux-team")]

    def test_no_screen_text_still_says_the_old_name(self):
        for f in self.FILES:
            for line in read(*f).splitlines():
                if re.match(r"\s*(//|#|/\*)", line):
                    continue                                    # comments are not screen text
                self.assertNotRegex(line, r"(tr\(|data-t=|ai\()[^\n]*(내 질문의 답|Answers tab|'Answers'|\"Answers\"|in Answers)", f)

    def test_the_names(self):
        h = read("share", "office", "team.html")
        self.assertIn('id="tab-answers" data-tab="answers" aria-controls="main" data-t="대화|Conversations">대화</button>', h)
        self.assertIn("tr('대화', 'Conversations') + (na", h)
        self.assertIn("tr(`대화 목록으로, 열린 대화 ${its.length}개`, `Back to conversations, ${its.length} open`)", h)
        self.assertIn("${tr('대화', 'Conversations')}<em>${its.length}</em>", h)
        self.assertIn("tr('열린 대화 목록', 'Open conversations')", h)
        self.assertIn("tr('남은 대화가 없습니다', 'No conversations left')", h)
        self.assertIn("tr('대화', 'Conversations')", read("share", "office", "shell.js"))
        self.assertIn("Conversations tab", read("bin", "hivemux-team"))


class MarkAllDone(unittest.TestCase):
    """The list carries its own "mark all done": wide and narrow, no confirm, the same reply/done path as one answer"""
    def setUp(self):
        self.html = read("share", "office", "team.html")

    def test_the_button_sits_in_the_list_in_both_layouts(self):
        live = self.html[self.html.index("function ansLive(t)"):self.html.index("function ansEmptyHtml")]
        self.assertEqual(live.count('class="alist"'.replace('class="alist"', 'card alist')), 2)
        self.assertIn('<div class="alhead">${ansAllBtn(true)}</div><div class="al">', live)       # narrow list
        self.assertIn("<span>${tr('최신순', 'Newest first')}</span>${ansAllBtn(false)}", live)     # wide list
        self.assertNotIn("its.length > 1 && !narrow", live)                                      # no longer hidden at 390

    def test_it_marks_every_open_answer_without_asking(self):
        act = re.search(r"adoneall: \(\) => \{.*?\},\n", self.html).group(0)
        self.assertIn("ansOpen(team() || {})", act)
        self.assertIn("ansDone(its)", act)
        self.assertNotIn("ask(", act)
        done = self.html[self.html.index("async function ansDone("):]
        done = done[:done.index("\n}\n")]
        self.assertIn("list.map(a => post('/team/reply/done'", done)    # the path of one answer, once per answer


if __name__ == "__main__":
    unittest.main()
