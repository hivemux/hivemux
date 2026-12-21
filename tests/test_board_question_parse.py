"""The Board turns a question's choices into buttons however the role wrote them: A. / A) / A: / (a) / **A** / - A (추천), one line or one
per line, in order from A; plain questions stay plain."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json
import os
import shutil
import subprocess
import unittest

HTML = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "share", "office", "team.html")


@unittest.skipUnless(shutil.which("node"), "node is needed to run the page's parser")
class QParse(unittest.TestCase):
    def parse(self, body):
        src = open(HTML, encoding="utf-8").read()
        js = src[src.index("function qParse(body) {"):src.index("// A question is told apart")]
        r = subprocess.run(["node", "-e", js + "\nconsole.log(JSON.stringify(qParse(JSON.parse(process.argv[1]))))", json.dumps(body)],
                           capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def keys(self, body):
        return [o["k"] for o in self.parse(body)["opts"]]

    def test_forms(self):
        for body in ("q?\nA. 하나\nB. 둘", "q?\nA) 하나\nB) 둘", "q?\n- (a) 하나\n- (b) 둘", "q?\n**A** 하나\n**B** 둘",
                     "q?\n- A (추천) 하나\n- B 둘", "q?\nA: 하나\nB: 둘", "질문입니다. A: 하나. B: 둘."):
            self.assertEqual(self.keys(body), ["A", "B"], body)

    def test_recommended_is_marked_and_text_is_clean(self):
        p = self.parse("q?\n- (a) 하나 (추천)\n- (b) 둘")
        self.assertTrue(p["opts"][0]["rec"])
        self.assertFalse(p["opts"][1]["rec"])

    def test_letter_written_twice_shows_once(self):
        # questions.md: "(recommended) A. A. 배포 — …" drew "A  A. 배포"
        p = self.parse("q?\n(recommended) A. A. 배포 — 지금\nB. B. 보류\nC. Also fine")
        self.assertEqual([o["text"] for o in p["opts"]], ["배포 — 지금", "보류", "Also fine"])
        self.assertTrue(p["opts"][0]["rec"])

    def test_plain_questions_and_out_of_order_stay_plain(self):
        self.assertEqual(self.keys("이름을 알려 주세요."), [])
        self.assertEqual(self.keys("q?\n- (b) 하나\n- (c) 둘"), [])
        self.assertEqual(self.keys("q?\nA. 하나만 있음"), [])


if __name__ == "__main__":
    unittest.main()
