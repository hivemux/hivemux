"""An option text must not open with its own letter label (it clashed with the auto letter: "Choice E" was read as mockup E), and a picked
option's answer line carries the option text: "Choice E · name — comment"."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, io, json, os, shutil, subprocess, sys, tempfile, unittest
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "bin")
HTML = os.path.join(ROOT, "share", "office", "team.html")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_optletter", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_optletter", l)); l.exec_module(T)


class Clash(unittest.TestCase):
    def test_label_openers_are_refused(self):
        for t in ("B 지키는 쪽", "G 미니멀 벌", "안 C — 이유", "A. 하나", "(b) 둘", "B) 셋", "옵션 D 넷", "Option C: x", "c 소문자",
                  "B Keep it", "C Ship now", "D Rollback — safe", "B keep it", "A안 유지", "B안", "X 기능 켜기", "Option B", "Choice E", "plan C", "B"):
            self.assertTrue(T.option_label_clash(t), t)

    def test_plain_names_pass(self):
        for t in ("올림 — 바로", "A new approach", "Keep the lock", "미니멀 벌 — 짧게", "I think so", "Bold 제목", "3안 — 숫자",
                  "a 1-line fix", "A 2-step rollout", "Plan a migration — safe", "C++ 유지", "E2E 검사", "Q&A", "AI 도우미", "B안정화",
                  "Options to keep", "Plans for later", "Choices first", "Plane ride first"):
            self.assertEqual(T.option_label_clash(t), "", t)

    def test_ask_dies_with_one_line(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(d, ".hivemux"))
        saved = (T.project, T.lang)
        self.addCleanup(lambda: setattr(T, "project", saved[0]) or setattr(T, "lang", saved[1]))
        T.project = lambda s: ("p", d)
        T.lang = lambda: "ko"
        with self.assertRaises(SystemExit) as cm, redirect_stdout(io.StringIO()):
            T.ask_cmd(None, ["고를까요?", "--option", "G 미니멀 벌 — 짧게", "--option", "올림 — 바로"])
        self.assertNotEqual(cm.exception.code, 0)
        self.assertFalse(os.path.exists(os.path.join(d, ".hivemux", "questions.md")))


@unittest.skipUnless(shutil.which("node"), "node is needed to run the page's code")
class Compose(unittest.TestCase):
    def compose(self, body, pick, draft):
        src = open(HTML, encoding="utf-8").read()
        parse = src[src.index("function qParse(body) {"):src.index("// A question is told apart")]
        comp = src[src.index("const qCompose = q => {"):src.index("S.picks = {};")]
        js = ("const tr = (ko, en) => ko; const qKey = q => q.id; const S = {picks: {}, drafts: {}};\n" + parse + "\n" + comp +
              "\nconst q = JSON.parse(process.argv[1]); S.picks[q.id] = q.pick || undefined; S.drafts[q.id] = q.draft; console.log(JSON.stringify(qCompose(q)))")
        r = subprocess.run(["node", "-e", js, json.dumps({"id": "x", "body": body, "pick": pick, "draft": draft})], capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_pick_carries_the_option_text(self):
        body = "고를까요?\nA. 크게 — 눈에 띔\nB. 작게 — 조용\nC. G 미니멀 벌 — 짧게\nD. 둘 다"
        self.assertEqual(self.compose(body, "C", ""), "선택 C · G 미니멀 벌")
        self.assertEqual(self.compose(body, "A", "이걸로"), "선택 A · 크게 — 이걸로")
        self.assertEqual(self.compose(body, "", "그냥 글"), "그냥 글")


if __name__ == "__main__":
    unittest.main()
