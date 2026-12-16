import json
import os
import subprocess
import sys
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "hivemux-artifacts")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def publish(aid, title, path, at, session):
    return json.dumps({"timestamp": at, "cwd": "/w/proj", "sessionId": session, "toolUseResult": {
        "artifact_id": aid, "url": "https://claude.ai/artifacts/" + aid, "title": title, "path": path, "seq": 1}}) + "\n"


class DocsArtifactsListTest(unittest.TestCase):
    def test_list_shows_each_artifact_with_the_account_it_belongs_to(self):
        """`hivemux-artifacts list --json` reads the transcripts and names the hivemux account of each artifact's email, newest first"""
        with tempfile.TemporaryDirectory() as home:
            data = os.path.join(home, "data")
            page = os.path.join(home, "page.html")
            write(page, "<title>x</title>")
            write(os.path.join(home, ".claude.json"), json.dumps({"oauthAccount": {"emailAddress": "me@example.com"}}))
            write(os.path.join(data, "hivemux", "accounts", "work", ".claude.json"),
                  json.dumps({"oauthAccount": {"emailAddress": "boss@example.com"}}))
            proj = os.path.join(home, ".claude", "projects", "p")
            write(os.path.join(proj, "a.jsonl"),
                  "The user's email address is me@example.com\n" + publish("art_a", "Plan A", page, "2026-01-01T10:00:00Z", "s1"))
            write(os.path.join(proj, "b.jsonl"),
                  "The user's email address is boss@example.com\n" + publish("art_b", "Plan B", "", "2026-02-01T10:00:00Z", "s2"))
            env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, "XDG_DATA_HOME": data}
            r = subprocess.run([sys.executable, "-I", BIN, "list", "--json"], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            items = json.loads(r.stdout)
            self.assertEqual([i["id"] for i in items], ["art_b", "art_a"])
            self.assertEqual([(i["title"], i["email"], i["account"]) for i in items],
                             [("Plan B", "boss@example.com", "work"), ("Plan A", "me@example.com", "default")])
            self.assertEqual(items[1]["url"], "https://claude.ai/artifacts/art_a")
            self.assertTrue(items[1]["copy"])


if __name__ == "__main__":
    unittest.main()
