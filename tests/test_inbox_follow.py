"""D: what a role's turn ends with decides whether the work it was sent is still open (read from the transcript's tail)."""
import importlib.machinery, importlib.util, json, os, sys, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_d", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_d", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)
import hivemux_inbox as hi


def transcript(text, tool_last=False):
    f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
    rows = [{"message": {"role": "user", "content": "go"}},
            {"message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}]
    if tool_last:
        rows.append({"message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Bash", "input": {}}]}})
    for r in rows:
        f.write(json.dumps(r) + "\n")
    f.close()
    return f.name


class Follow(unittest.TestCase):
    def open_one(self):
        folder = tempfile.mkdtemp()
        ib = hi.Inbox(folder)
        sent = []
        mid = ib.send("dev", "lead", "do x")
        ib.deliver("dev", lambda r, t: sent.append(t) or True)
        ib.ack("dev", sent[0])
        return folder, ib, mid

    def test_closing_lines_close(self):
        for text in ("did it\nDone: x merged", "Blocked: need a key", "ok\nQueued: patch 3", "**Done:** x"):
            folder, ib, mid = self.open_one()
            team.inbox_turn_end("s", folder, "dev", transcript(text))
            self.assertEqual(ib.open_items("dev"), [], text)

    def test_a_reply_without_one_leaves_it_open(self):
        for text in ("I will look at it next", "Doing x. Done with part one but more to go"):
            folder, ib, mid = self.open_one()
            team.inbox_turn_end("s", folder, "dev", transcript(text))
            self.assertEqual([m["id"] for m in ib.open_items("dev")], [mid], text)

    def test_text_reply_found_behind_a_tool_call(self):
        folder, ib, mid = self.open_one()
        team.inbox_turn_end("s", folder, "dev", transcript("Done: x", tool_last=True))
        self.assertEqual(ib.open_items("dev"), [])

    def test_time_scale(self):
        os.environ["HIVEMUX_TIME_SCALE"] = "60"
        try:
            self.assertEqual(team.open_after(), 10)
        finally:
            del os.environ["HIVEMUX_TIME_SCALE"]
        self.assertEqual(team.open_after(), 600)


if __name__ == "__main__":
    unittest.main()
