"""D: what a role's turn ends with decides whether the work it was sent is still open (read from the transcript's tail)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, json, os, sys, tempfile, unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_d", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_d", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)
import hivemux_inbox as hi


def transcript(text, tool_last=False, prompt="go"):
    f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
    rows = [{"message": {"role": "user", "content": prompt}},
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

    def test_closed_with_no_reply_tells_the_sender(self):
        folder, ib, mid = self.open_one()
        team.inbox_turn_end("s", folder, "dev", transcript("Done: x"))
        notes = [ib.message("lead", i) for i in ib.ids("lead")]
        hit = [n for n in notes if n["from"] == "hivemux"]
        self.assertEqual(len(hit), 1, notes)
        self.assertIn(f"[m{mid}]", hit[0]["body"])
        self.assertIn("no reply", hit[0]["body"])

    def test_no_notice_for_a_message_the_sender_withdrew_or_replaced(self):
        for how in ("withdrawn", "closed"):
            folder, ib, mid = self.open_one()
            hi._write(ib.path("dev", mid, how), "{}")          # the sender settled it (send --replaces) while the role had it open
            team.inbox_turn_end("s", folder, "dev", transcript(f"Done: [m{mid}] x"))
            self.assertEqual([n for n in (ib.message("lead", i) for i in ib.ids("lead")) if n["from"] == "hivemux"], [], how)

    def test_closed_after_a_reply_stays_quiet(self):
        folder, ib, mid = self.open_one()
        ib.send("lead", "dev", "here is the answer")
        team.inbox_turn_end("s", folder, "dev", transcript("Done: x"))
        self.assertEqual([n for n in (ib.message("lead", i) for i in ib.ids("lead")) if n["from"] == "hivemux"], [])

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


class S3(unittest.TestCase):
    """S3: a closing line settles only what it names (else the newest); woken work is chased again once; queue rejects are chased."""
    def setUp(self):
        self.kicks = []
        old = team.inbox_kick
        team.inbox_kick = lambda session: self.kicks.append(session)    # never start a real runner
        self.addCleanup(setattr, team, "inbox_kick", old)

    def two(self, frm2="lead", body2="do y"):
        folder = tempfile.mkdtemp()
        ib = hi.Inbox(folder)
        ids = []
        for frm, body in (("lead", "do x"), (frm2, body2)):
            sent = []
            mid = ib.send("dev", frm, body)
            ib.deliver("dev", lambda r, t: sent.append(t) or True)
            ib.ack("dev", sent[0])
            ids.append(mid)
            os.utime(ib.path("dev", mid, "acked"), None)
        return folder, ib, ids

    def test_done_naming_one_leaves_the_other_open(self):
        folder, ib, (a, b) = self.two()
        team.inbox_turn_end("s", folder, "dev", transcript(f"Done: [m{a}] x merged"))
        self.assertEqual([m["id"] for m in ib.open_items("dev")], [b])

    def test_done_naming_nothing_closes_only_the_newest(self):
        folder, ib, (a, b) = self.two()
        team.inbox_turn_end("s", folder, "dev", transcript("Done: it is in"))
        self.assertEqual([m["id"] for m in ib.open_items("dev")], [a])

    def test_second_handler_on_one_done_line_does_not_close_the_next_one(self):
        folder, ib, (a, b) = self.two()
        line = transcript(f"Done: [m{a}] x merged")
        team.inbox_turn_end("s", folder, "dev", line)
        team.inbox_turn_end("s", folder, "dev", line)                       # a is closed already: the line still names it
        self.assertEqual([m["id"] for m in ib.open_items("dev")], [b])

    def test_a_turn_end_kicks_the_runner_while_any_work_is_open_acked_or_woken(self):
        folder, ib, mid = Follow.open_one(self)
        team.inbox_turn_end("s", folder, "dev", transcript("looking"))
        self.assertEqual(self.kicks, ["s"])                    # acked, open: one place arms the runner for it
        self.kicks.clear()
        ib.mark_woken("dev", mid)
        team.inbox_turn_end("s", folder, "dev", transcript("looking"))
        self.assertEqual(self.kicks, ["s"])

    def test_woken_work_is_chased_again_after_a_turn_without_a_closing_line_twice_at_most(self):
        folder, ib, mid = Follow.open_one(self)
        ib.mark_woken("dev", mid)
        self.assertEqual(ib.open_items("dev"), [])
        team.inbox_turn_end("s", folder, "dev", transcript("looking"))      # a turn that closes nothing arms it
        self.assertEqual([m["id"] for m in ib.open_items("dev")], [mid])
        ib.mark_woken("dev", mid)
        team.inbox_turn_end("s", folder, "dev", transcript("looking again"))
        self.assertEqual(ib.open_items("dev"), [])                          # the second wake was the last

    def woken(self, ib, ids):
        for i in ids:
            ib.mark_woken("dev", i)
        w = ib.send("dev", "hivemux", "Open work: " + "; ".join(f"[m{i}] from lead: x" for i in ids))
        return w

    def test_a_done_after_a_wake_closes_the_woken_item_named_or_bare(self):
        for line in ("Done: [m%s] x merged", "Blocked: waiting for the key"):
            folder, ib, (a, b) = self.two()
            w = self.woken(ib, [a])
            text = line % a if "%s" in line else line
            team.inbox_turn_end("s", folder, "dev", transcript(text, prompt=f"[m{w}] from hivemux: read /x/{w}.msg"))
            self.assertTrue(os.path.exists(ib.path("dev", a, "closed")), text)
            self.assertFalse(os.path.exists(ib.path("dev", b, "closed")), text)

    def test_bare_done_closes_what_the_turn_answered_not_the_newest(self):
        folder, ib, (a, b) = self.two()
        team.inbox_turn_end("s", folder, "dev", transcript("Done: it is in", prompt=f"[m{a}] from lead: do x"))
        self.assertEqual([m["id"] for m in ib.open_items("dev")], [b])

    def test_n_m1_a_prompt_landing_right_after_the_reply_is_not_what_it_answered(self):
        folder, ib, (a, b) = self.two()
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        rows = [{"message": {"role": "user", "content": f"[m{a}] from lead: do x"}},
                {"message": {"role": "assistant", "content": [{"type": "text", "text": "Done: it is in"}]}},
                {"message": {"role": "user", "content": f"[m{b}] from lead: do y"}}]
        f.write("\n".join(json.dumps(r) for r in rows) + "\n")
        f.close()
        team.inbox_turn_end("s", folder, "dev", f.name)
        self.assertEqual([m["id"] for m in ib.open_items("dev")], [b])

    def test_r1_a_turn_with_several_text_rows_still_answers_its_own_prompt(self):
        folder, ib, (a, b) = self.two()
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        T = lambda t: {"message": {"role": "assistant", "content": [{"type": "text", "text": t}]}}
        rows = [{"message": {"role": "user", "content": f"[m{a}] from lead: do x"}}, T("Looking at x."),
                {"message": {"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "Bash", "input": {}}]}},
                {"message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "ok"}]}},
                T("Done: it is in"), {"message": {"role": "user", "content": f"[m{b}] from lead: do y"}}]
        f.write("\n".join(json.dumps(r) for r in rows) + "\n")
        f.close()
        team.inbox_turn_end("s", folder, "dev", f.name)
        self.assertEqual([m["id"] for m in ib.open_items("dev")], [b])

    def test_s3_injected_rows_are_not_the_prompt_the_turn_answered(self):
        folder, ib, (a, b) = self.two()
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        U = lambda t: {"message": {"role": "user", "content": t}}
        rows = [U(f"[m{a}] from lead: do x"), U(f"<system-reminder>notes mention [m{b}]</system-reminder>"),
                {"message": {"role": "assistant", "content": [{"type": "text", "text": "Done: it is in"}]}}]
        f.write("\n".join(json.dumps(r) for r in rows) + "\n")
        f.close()
        team.inbox_turn_end("s", folder, "dev", f.name)
        self.assertEqual([m["id"] for m in ib.open_items("dev")], [b])

    def test_s3_injected_block_and_prompt_in_one_row(self):
        folder, ib, (a, b) = self.two()
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        rows = [{"message": {"role": "user", "content": [{"type": "text", "text": f"<system-reminder>notes [m{b}]</system-reminder>"},
                                                         {"type": "text", "text": f"[m{a}] from lead: do x"}]}},
                {"message": {"role": "assistant", "content": [{"type": "text", "text": "Done: it is in"}]}}]
        f.write("\n".join(json.dumps(r) for r in rows) + "\n")
        f.close()
        team.inbox_turn_end("s", folder, "dev", f.name)
        self.assertEqual([m["id"] for m in ib.open_items("dev")], [b])

    def test_s3_prompt_far_back_behind_big_tool_output_is_still_found(self):
        folder, ib, (a, b) = self.two()
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        big = {"message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "x" * 100_000}]}}
        rows = [{"message": {"role": "user", "content": f"[m{a}] from lead: do x"}}] + [big] * 4 + [
            {"message": {"role": "assistant", "content": [{"type": "text", "text": "Done: it is in"}]}}]
        f.write("\n".join(json.dumps(r) for r in rows) + "\n")
        f.close()
        self.assertIn(f"[m{a}]", team.turn_prompt_text(f.name))
        team.inbox_turn_end("s", folder, "dev", f.name)
        self.assertEqual([m["id"] for m in ib.open_items("dev")], [b])

    def test_tool_loaded_row_mid_turn_is_not_the_prompt(self):
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        A = lambda b: {"message": {"role": "assistant", "content": b}}
        rows = [{"message": {"role": "user", "content": "real prompt"}},
                A([{"type": "tool_use", "id": "t", "name": "ToolSearch", "input": {}}]),
                {"message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "ok"},
                                                         {"type": "text", "text": "Tool loaded."}]}},
                A([{"type": "text", "text": "Done: x"}])]
        f.write("\n".join(json.dumps(r) for r in rows) + "\n")
        f.close()
        self.assertEqual(team.turn_prompt_text(f.name), "real prompt")

    def test_n_l2_done_naming_the_wake_itself_closes_what_it_listed(self):
        folder, ib, (a, b) = self.two()
        w = self.woken(ib, [a])
        team.inbox_turn_end("s", folder, "dev", transcript(f"Done: [m{w}] x is merged", prompt=f"[m{w}] from hivemux: read /x/{w}.msg"))
        self.assertTrue(os.path.exists(ib.path("dev", a, "closed")))
        self.assertFalse(os.path.exists(ib.path("dev", b, "closed")))

    def test_ids_on_bullets_under_done_count_and_quoted_ones_do_not(self):
        folder, ib, (a, b) = self.two()
        team.inbox_turn_end("s", folder, "dev", transcript(f"Done:\n- [m{a}] x merged\n\nnext: [m{b}] later"))
        self.assertEqual([m["id"] for m in ib.open_items("dev")], [b])
        folder, ib, (a, b) = self.two()
        team.inbox_turn_end("s", folder, "dev", transcript(f'Done: [m{a}] in; "[m{b}] also do y" not started'))
        self.assertEqual([m["id"] for m in ib.open_items("dev")], [b])

    def test_lead_digest_names_open_work_and_sent_back_pieces_once_per_change(self):
        folder, ib, _ = self.two()
        os.makedirs(os.path.join(folder, ".hivemux", "queue", "rejected"))
        got = []
        cfg = {"role": [{"id": "lead", "lead": True}, {"id": "dev"}], "queue": {}}
        with mock.patch.object(team, "team_dir", return_value=os.path.join(folder, ".hivemux")), mock.patch.object(team, "queue_on", return_value=True), \
                mock.patch.object(team, "send_msg", lambda s, to, text, frm="", kind="action", at=0: got.append((to, kind, text))):
            team.lead_digest(ib, "s", folder, cfg)
            team.lead_digest(ib, "s", folder, cfg)                     # unchanged: silent
            self.assertEqual(len(got), 1)
            self.assertEqual(got[0][:2], ("lead", "fyi"))
            self.assertIn("dev 2", got[0][2])
            open(os.path.join(folder, ".hivemux", "queue", "rejected", "dev__fix-7.patch"), "w").write("x")
            team.lead_digest(ib, "s", folder, cfg)                     # changed but within 30 min: waits
            self.assertEqual(len(got), 1)
            dj = os.path.join(folder, ".hivemux", "digest.json")
            d = json.load(open(dj)); d["at"] = 0; json.dump(d, open(dj, "w"))
            team.lead_digest(ib, "s", folder, cfg)
            self.assertEqual(len(got), 2)
            self.assertIn("Sent back and still open: 1 (dev/fix-7)", got[1][2])

    def test_follow_never_wakes_the_lead_and_names_every_item_it_marks(self):
        folder = tempfile.mkdtemp()
        ib = hi.Inbox(folder)
        for role, frm, n in (("lead", "dev", 1), ("dev", "lead", 7)):
            for k in range(n):
                sent = []
                ib.send(role, frm, f"task {k}")
                ib.deliver(role, lambda r, t: sent.append(t) or True)
                ib.ack(role, sent[0])
        sentmsgs = []
        olds = (team.panes, team.tmux, team.send_msg, team.open_after)
        team.panes = lambda s: [{"role": "lead", "cmd": "claude", "pane": "%1"}, {"role": "dev", "cmd": "claude", "pane": "%2"}]
        team.tmux = lambda *a: "done" if "@claude_state" in a else "0"
        team.send_msg = lambda s, to, text, frm="", kind="action", at=0: sentmsgs.append((to, text))
        team.open_after = lambda: 0
        try:
            team.inbox_follow(ib, "s", folder, {"role": [{"id": "lead", "lead": True}, {"id": "dev"}]})
        finally:
            team.panes, team.tmux, team.send_msg, team.open_after = olds
        wakes = [x for x in sentmsgs if x[1].startswith("Open work")]
        self.assertEqual([w[0] for w in wakes], ["dev"])
        self.assertEqual(len(__import__("re").findall(r"\[m[0-9a-f]+\]", wakes[0][1])), 7)    # all 7 named, not 5

    def test_s_l1_a_renamed_resubmit_or_a_period_closes_the_reject_not_the_newest_other(self):
        for said in ("Queued: fix-7b.", "Queued: fix-7c (sent again)", "Queued: fix-7."):
            folder, ib, (a, b) = self.two("queue", "queue: fix-7 was rejected, it does not apply. Rebase")
            team.inbox_turn_end("s", folder, "dev", transcript(said))
            self.assertEqual([m["id"] for m in ib.open_items("dev")], [a], said)

    def test_s_m5_queued_line_closes_a_queue_notice_only_after_a_submission_when_queue_is_on(self):
        folder, ib, (a, b) = self.two("queue", "queue: fix-7 was rejected, it does not apply. Rebase")
        on = mock.patch.object(team, "load", return_value={"queue": {}, "role": []})
        with on, mock.patch.object(team, "team_dir", return_value=folder):
            team.inbox_turn_end("s", folder, "dev", transcript("Queued: fix-7"))
            self.assertIn(b, [m["id"] for m in ib.open_items("dev")])            # nothing submitted: stays open
            q = os.path.join(folder, ".hivemux", "queue")
            os.makedirs(q, exist_ok=True)
            open(os.path.join(q, "dev__fix-7.msg"), "w").write("x")
            team.inbox_turn_end("s", folder, "dev", transcript("Queued: fix-7"))
            self.assertNotIn(b, [m["id"] for m in ib.open_items("dev")])
        for sub in ("rejected", os.path.join("rejected", "closed")):       # a piece the queue sent back is no new submission
            folder = tempfile.mkdtemp()
            os.makedirs(os.path.join(folder, ".hivemux", "queue", sub))
            open(os.path.join(folder, ".hivemux", "queue", sub, "dev__fix-7.msg"), "w").write("x")
            self.assertFalse(team.queue_submitted(folder, "dev", 0), sub)
        folder, ib, (a, b) = self.two("queue", "queue: fix-7 was rejected, it does not apply. Rebase")
        with mock.patch.object(team, "load", return_value={"role": []}), mock.patch.object(team, "team_dir", return_value=folder):
            team.inbox_turn_end("s", folder, "dev", transcript("Queued: fix-7"))   # [queue] off: as before
        self.assertNotIn(b, [m["id"] for m in ib.open_items("dev")])

    def test_s_l1_reject_notice_is_anchored_and_may_carry_a_for_prefix(self):
        for body, want in (("queue: fix-7 could not be committed: x", True), ("(for dev9: no such role) queue: fix-7 was rejected, x", True),
                           ("queue: shipping the batch with fix-7 failed on a file it changed; x", True),
                           ("queue: build 5 is live: the piece was rejected earlier", False)):
            self.assertEqual(bool(hi.REJECT_RE.match(body)), want, body)
        self.assertEqual(hi.QUEUE_TASK.match("(for dev9: no such role) queue: fix-7 was rejected").group(1), "fix-7")

    def test_s_l2_woken_count_is_kept_under_concurrent_marks(self):
        import threading
        folder = tempfile.mkdtemp()
        ib = hi.Inbox(folder)
        ts = [threading.Thread(target=ib.mark_woken, args=("dev", "abc123abc")) for _ in range(6)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(ib.woken_n("dev", "abc123abc"), 6)

    def test_queue_reject_is_followed_and_closed_by_its_task_but_other_queue_notes_are_not(self):
        folder, ib, (a, b) = self.two("queue", "queue: fix-7 was rejected, it does not apply. Rebase")
        c = ib.send("dev", "queue", "queue: build 123 is live: x")
        sent = []
        ib.deliver("dev", lambda r, t: sent.append(t) or True)
        ib.ack("dev", sent[0])
        keep = [m for m in ib.open_items("dev") if hi.followable(m)]
        self.assertEqual(sorted(m["id"] for m in keep), sorted([a, b]))
        team.inbox_turn_end("s", folder, "dev", transcript("Done: fix-7 sent again"))
        self.assertEqual([m["id"] for m in ib.open_items("dev") if hi.followable(m)], [a])
