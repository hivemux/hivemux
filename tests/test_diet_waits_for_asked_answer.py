import importlib.machinery, importlib.util, os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "bin"))


def load():
    path = os.path.join(ROOT, "bin", "hivemux-team")
    loader = importlib.machinery.SourceFileLoader("hivemux_team_under_test", path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class DietWaitsForUnreadAnswer(unittest.TestCase):
    def test_answer_to_users_question_is_not_cleared_unread(self):
        ht = load()
        opts = {"@hivemux-diet": "", "@claude_state": "done", "@hivemux-asked": "1"}
        began = []
        role = {"id": "dev", "diet": {"how": "notes", "at": "120", "notes": "3000"}}
        with tempfile.TemporaryDirectory() as d:
            def tmux(*a):
                if a[0] == "show":
                    return opts.get(a[-1], "") + "\n"
                if a[0] == "set":
                    if "-pu" in a:
                        opts.pop(a[-1], None)
                    else:
                        opts[a[-2]] = a[-1]
                return ""
            stubs = {
                "tmux": tmux,
                "role_of": lambda pane: ("s", d, {"role": [role]}, role),
                "ctx_tokens": lambda *a, **k: 130000,
                "diet_line": lambda *a: 120000,
                "diet_begin": lambda *a: began.append(a),
                "asks_user": lambda text: False,
                "last_answer": lambda t: "an answer",
                "waits_start": lambda *a: None,
                "new_questions": lambda *a: False,
                "watched": lambda *a: False,
                "wait_free": lambda *a: True,
                "prompt_free": lambda *a: True,
                "type_in": lambda *a, **k: None,
            }
            old = {}
            for k, v in stubs.items():
                if hasattr(ht, k):
                    old[k] = getattr(ht, k)
                    setattr(ht, k, v)
            real_sleep, real_popen = ht.time.sleep, subprocess.Popen
            ht.time.sleep = lambda s: None
            subprocess.Popen = lambda *a, **k: None
            try:
                ht.on_stop("%1", "/nonexistent-transcript")
            finally:
                ht.time.sleep, subprocess.Popen = real_sleep, real_popen
        self.assertEqual(began, [], "diet began over an answer the user has not seen")
        self.assertEqual(opts.get("@hivemux-diet"), "pending")


if __name__ == "__main__":
    unittest.main()
