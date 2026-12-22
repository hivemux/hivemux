"""Review of ccc45f6 (lead): no wakes for K2 merges (H1), failed is no stall (M4), one digest (M5), squash counts as on base (H2), knobs (L10)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, sys, time, unittest, tempfile, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_stall_step3a import Stall as Base, team, git, hivemux_queue


class Fix(Base):
    def sent(self):
        out = []
        team.send_msg = lambda session, to, text, frm="", kind="action", at=0: out.append((to, text, kind))
        return out

    def test_h1_k2_merge_records_are_not_watched(self):
        team.deploy_record(self.d, "dev", "abc1234", "merge", "done", now=1000)
        self.assertEqual(team.stalls(self.d, 1000 + 9 * 86400), [])
        self.assertFalse(team.watching_stalls(self.d))

    def test_h3_stall_check_during_a_long_run_sends_stalled(self):
        sent = self.sent()
        now = time.time()
        self.state(stage="test", item="dev1:x", since=now - 400, beat=now - 400)
        old = team.folders
        team.folders = lambda: {"s": self.d}
        try:
            team._stall_tick(self.d)
        finally:
            team.folders = old
        self.assertEqual(len(sent), 1)
        self.assertTrue(sent[0][1].startswith("Stalled:"))

    def test_m4_failed_record_is_no_stall_and_the_running_stage_is_named(self):
        team.deploy_record(self.d, "dev", "r1", "deploy", "fail", now=1000)
        self.assertEqual(team.stalls(self.d, 1000 + 9000), [])
        team.deploy_record(self.d, "dev", "r2", "deploy", "run", now=1000)
        s = team.stalls(self.d, 1000 + 9000)
        self.assertEqual([x["what"] for x in s], ["dev r2 deploy"])

    def test_m5_one_digest_fyi_at_most_every_half_hour(self):
        sent = self.sent()
        now = time.time()
        for i, lane in ((1, "dev"), (2, "prod"), (3, "web")):
            team.deploy_record(self.d, lane, f"r{i}", "deploy", "run", now=now - 3000)
        team.stall_follow("s", self.d)
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][2], "fyi")
        for x in ("r1", "r2", "r3"):
            self.assertIn(x, sent[0][1])
        team.deploy_record(self.d, "ios", "r4", "deploy", "run", now=now - 2900)
        team.stall_follow("s", self.d)
        self.assertEqual(len(sent), 1)               # within 30 min: waits

    def test_m5_first_look_marks_old_ones_without_waking(self):
        sent = self.sent()
        team.deploy_record(self.d, "dev", "old", "deploy", "run", now=time.time() - 5 * 86400)
        team.stall_follow("s", self.d)
        self.assertEqual(sent, [])
        self.assertEqual(len(team.stalls(self.d)), 1)

    def test_queue_stall_is_an_action_wake_at_once(self):
        sent = self.sent()
        now = time.time()
        self.state(stage="test", item="dev1:x", since=now - 400, beat=now - 400)
        team.stall_follow("s", self.d)
        self.assertEqual((sent[0][0], sent[0][2]), ("lead", "action"))

    def test_l10_knobs_wake_off_and_minutes(self):
        sent = self.sent()
        now = time.time()
        self.conf('[queue]\nqa = ["qa"]\n[stall]\nwake = false\n')
        self.state(stage="test", since=now - 400, beat=now - 400)
        self.assertFalse(team.stall_follow("s", self.d))
        self.assertEqual(sent, [])
        self.conf('[queue]\nqa = ["qa"]\n[stall]\nqueue_min = 10\n')
        self.assertEqual(team.stalls(self.d, now), [])


class Squash(unittest.TestCase):
    def test_squash_merge_counts_as_on_the_base(self):
        t = tempfile.mkdtemp()
        remote, work = os.path.join(t, "r.git"), os.path.join(t, "w")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", remote])
        subprocess.run(["git", "clone", "-q", remote, work], capture_output=True)
        git(work, "checkout", "-q", "-b", "main")
        git(work, "commit", "-q", "--allow-empty", "-m", "a")
        git(work, "push", "-q", "origin", "main")
        git(work, "checkout", "-q", "-b", "tip")
        open(os.path.join(work, "f.txt"), "w").write("x\n")
        git(work, "add", "f.txt")
        git(work, "commit", "-q", "-m", "piece")
        sha = git(work, "rev-parse", "HEAD")
        git(work, "checkout", "-q", "main")
        git(work, "merge", "-q", "--squash", "tip")
        git(work, "commit", "-q", "-m", "squashed")
        git(work, "push", "-q", "origin", "main")
        os.makedirs(os.path.join(work, ".hivemux", "queue"))
        q = hivemux_queue.Queue(work, {"base": "main"}, os.path.join(t, "tip"))
        self.assertTrue(q.on_main(sha))

    def make(self, pieces, squash=True):
        t = tempfile.mkdtemp()
        remote, work = os.path.join(t, "r.git"), os.path.join(t, "w")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", remote])
        subprocess.run(["git", "clone", "-q", remote, work], capture_output=True)
        git(work, "checkout", "-q", "-b", "main")
        git(work, "commit", "-q", "--allow-empty", "-m", "a")
        git(work, "push", "-q", "origin", "main")
        git(work, "checkout", "-q", "-b", "tip")
        for n in pieces:
            open(os.path.join(work, n), "w").write(n + "\n")
            git(work, "add", n)
            git(work, "commit", "-q", "-m", "piece " + n)
        sha = git(work, "rev-parse", "HEAD")
        git(work, "checkout", "-q", "main")
        if squash:
            git(work, "merge", "-q", "--squash", "tip")
            git(work, "commit", "-q", "-m", "squashed")
            git(work, "push", "-q", "origin", "main")
        os.makedirs(os.path.join(work, ".hivemux", "queue"))
        return hivemux_queue.Queue(work, {"base": "main"}, os.path.join(t, "tip")), sha

    def test_n_m3_squash_of_several_pieces_is_on_the_base(self):
        q, sha = self.make(["f1.txt", "f2.txt", "f3.txt"])
        self.assertTrue(q.on_main(sha))

    def test_n_m3_not_merged_is_not_on_the_base(self):
        q, sha = self.make(["f1.txt", "f2.txt"], squash=False)
        self.assertFalse(q.on_main(sha))

    def test_r2_non_ascii_names_are_not_on_the_base_when_not_merged(self):
        q, sha = self.make(["한글.txt"], squash=False)
        self.assertFalse(q.on_main(sha))
        q, sha = self.make(["한글.txt", "a.txt"])
        self.assertTrue(q.on_main(sha))

    def unseen(self, q, sha, age):
        q.cfg["lead"] = "lead"
        got = []
        q.result = lambda role, text, notify=True: got.append((role, text))
        q.save_state({"unseen": {"r1": {"tip": sha, "at": int(__import__("time").time()) - age}}})
        q.recheck_unseen()
        return got, q.state().get("unseen")

    def test_an_unseen_entry_without_at_is_dropped_not_an_error(self):
        q, sha = self.make(["f1.txt"])
        q.save_state({"unseen": {"r1": {"tip": sha}}})
        q.recheck_unseen()
        self.assertFalse(q.state().get("unseen"))

    def test_r6_async_merge_seen_later_says_on_main_once(self):
        q, sha = self.make(["f1.txt", "f2.txt"])
        got, left = self.unseen(q, sha, 10)
        self.assertEqual([r for r, _ in got], ["lead"])
        self.assertIn("is on main now", got[0][1])
        self.assertFalse(left)

    def test_m4_old_shape_unseen_does_not_stop_the_queue(self):
        q, sha = self.make(["f1.txt", "f2.txt"])
        q.save_state({"unseen": {"tip": sha, "rel": "r1", "at": 1}})
        q.recheck_unseen()
        self.assertFalse(q.state().get("unseen"))

    def test_m1_two_unseen_ships_are_both_kept_and_told(self):
        q, sha = self.make(["f1.txt", "f2.txt"])
        q.cfg["lead"] = "lead"
        got = []
        q.result = lambda role, text, notify=True: got.append(text)
        now = int(__import__("time").time())
        q.save_state({"unseen": {"r1": {"tip": sha, "at": now}, "r2": {"tip": sha, "at": now}}})
        q.recheck_unseen()
        self.assertEqual(sorted(t.split()[1] for t in got), ["r1", "r2"])
        self.assertFalse(q.state().get("unseen"))

    def test_r6_not_seen_yet_waits_then_gives_up(self):
        q, sha = self.make(["f1.txt", "f2.txt"], squash=False)
        got, left = self.unseen(q, sha, 10)
        self.assertEqual((got, bool(left)), ([], True))
        got, left = self.unseen(q, sha, 7200)
        self.assertIn("still not on main", got[0][1])
        self.assertFalse(left)


for n in list(vars(Base)):
    if n.startswith("test_"):
        setattr(Fix, n, None)

if __name__ == "__main__":
    unittest.main()
