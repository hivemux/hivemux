"""Role records live in SQLite: ingest keeps every '## ' section, the ref file shrinks to what is undated, search output is
short, export gives the text back."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, shutil, sys, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
import hivemux_records as R


class Records(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.dated = [(f"12-{i % 28 + 1:02d} 결정 {i}", f"reason number {i} about payment retry and cache\n" + "line of detail\n" * 40) for i in range(40)]
        self.ref = "intro line\n\n## 중요한 파일\n- a.py\n- b.py\n\n" + "".join(f"## {t}\n{b}\n" for t, b in self.dated)
        open(os.path.join(self.d, "planner-ref.md"), "w").write(self.ref)
        open(os.path.join(self.d, "planner-old-1.md"), "w").write("## 11-02 old thing\nold body\n")
        open(os.path.join(self.d, "planner.md"), "w").write("## Now\nx\n")

    def test_ingest_counts_trim_search_export(self):
        r = R.ingest(self.d)
        self.assertEqual(r["sections"], 42)
        n = R.connect(self.d).execute("SELECT count(*) FROM records").fetchone()[0]
        self.assertEqual(n, 42)
        left = open(os.path.join(self.d, "planner-ref.md")).read()
        self.assertLess(len(left), 8000)
        self.assertIn("중요한 파일", left)
        self.assertNotIn("결정 3", left)
        self.assertFalse(os.path.exists(os.path.join(self.d, "planner-old-1.md")))
        self.assertTrue(os.path.exists(os.path.join(self.d, "planner.md")))
        self.assertTrue(any(f.startswith("planner-ref.") for f in os.listdir(os.path.join(self.d, "archive"))))
        out = R.search(self.d, "payment retry cache", n=50)
        self.assertTrue(0 < len(out) <= R.CAP + 100)
        self.assertEqual(R.search(self.d, 'weird ") OR (:', n=3) is not None, True)
        # export gives back every section's text
        text = R.export(self.d)
        for t, b in self.dated:
            self.assertIn(f"## {t}\n{b}", text)
        # again changes nothing
        self.assertEqual(R.ingest(self.d)["added"], 0)

    def test_add_show_backup(self):
        i = R.add(self.d, "qa", "12-18 check", "body text\n")
        self.assertIn("body text", R.show(self.d, i))
        self.assertIn("12-18 check", R.search(self.d, "body", role="qa"))
        self.assertEqual(R.search(self.d, "body", role="lead"), "")
        self.assertEqual(len([f for f in os.listdir(os.path.join(self.d, "archive")) if f.startswith("records-")]), 1)

    def test_plain_claude_diet_leaves_handoff_alone(self):
        # a non-team Claude's ref file (bin/hivemux-sdk) stays a file: no ingest, no `team ref` command in its ask
        import importlib.machinery, importlib.util
        l = importlib.machinery.SourceFileLoader("hm_team", os.path.join(BIN, "hivemux-team"))
        m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hm_team", l))
        l.exec_module(m)
        ref = os.path.join(self.d, "s1.notes-ref.md")
        open(ref, "w").write("## 12-01 a\nb\n")
        ask = m.notes_ask(os.path.join(self.d, "s1.notes.md"), 3000, ref)
        self.assertIn(ref, ask)
        self.assertNotIn("team ref", ask)
        self.assertEqual(open(ref).read(), "## 12-01 a\nb\n")
        self.assertFalse(os.path.exists(os.path.join(self.d, "records.sqlite")))


if __name__ == "__main__":
    unittest.main()
