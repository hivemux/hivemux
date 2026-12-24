"""Who waits on whom in a team: a role writes "Waiting: <role> — <what> (since 14:10)" in its notes, and when the
wait runs long while the other role rests, the other role is told. Read by code alone, so it costs no tokens until
someone is told. bin/hivemux-team runs it (waits-loop) while any such line is in the notes.
"""
import glob, os, re, time

WAIT_RE = re.compile(r"^\s*(?:[-*]\s*)?\**(?:Waiting|기다림)\s*:\**\s*(?P<who>.+?)(?:\s+-+\s+|\s*[—–]+\s*)(?P<what>.+?)\s*"
                     r"(?:\((?:since\s*)?(?P<h>\d{1,2}):(?P<m>\d{2})(?:\s*[A-Za-z]{2,5}|\s*부터)?\))?[.\s]*$", re.I)
HEAD_RE = re.compile(r"^\s*(?:[-*]\s*)?\**(?:Waiting|기다림)\s*:", re.I)      # a line that tries to be a wait
WAITED = 15 * 60        # a wait this long is worth a word
RESTING = 10 * 60       # the other role rests this long first
UNREAD = 60 * 60        # or this long with an answer not read yet (a word scrolls it away)
AGAIN = 60 * 60         # between two words about the same wait
TIMES = 3               # words at most about one wait
NOBODY_RE = re.compile(r"^(?:none|nobody|no one|n/a|nothing|-+|없음|사용자|유저|user|the user|<.*>|\(.*\))$", re.I)   # a wait on nobody, or on the person
EMPTY_RE = re.compile(r"^\s*(?:[-*]\s*)?\**(?:Waiting|기다림)\s*:\**\s*[\s(*]*(?:none|nobody|없음|n/a|-*)[\s).*]*$", re.I)


def unready(p, now):
    """The pane [(pane, state, state_at, busy)] may not be typed to yet: not resting long enough, or busy"""
    return not p or p[1] not in ("idle", "done") or p[3] or now - p[2] < (RESTING if p[1] == "idle" else UNREAD)


def since_epoch(h, m, now):
    """Today's h:m, or yesterday's when that is still to come"""
    t = time.localtime(now)
    at = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, int(h), int(m), 0, 0, 0, -1))
    return at - 86400 if at > now + 60 else at


def waits(notes_dir, now, seen=None, bad=None):
    """[(waiter role id, who, what, since)] from every role's notes. A line without a (since HH:MM) or with a bad one counts from when it was
    first seen (kept in seen; rewording the text restarts it); a line that cannot be read at all is added to bad as (role id, line).
    "Waiting: none" and a wait on the user are no wait: the user is asked through the questions file"""
    out = []
    for path in sorted(glob.glob(os.path.join(notes_dir, "*.md"))):
        rid = os.path.basename(path)[:-3]
        if "." in rid:                  # <role>.ref.md, <role>.last-answer.md
            continue
        try:
            text = open(path, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        for line in text.splitlines():
            mt = WAIT_RE.match(line)
            if not mt:
                if bad is not None and HEAD_RE.match(line) and not EMPTY_RE.match(line):
                    bad.append((rid, line.strip()[:120]))
                continue
            who, what = mt["who"].strip(" `*"), mt["what"].strip()
            if NOBODY_RE.match(who):
                continue
            if mt["h"] and 0 <= int(mt["h"]) < 24 and 0 <= int(mt["m"]) < 60:
                out.append((rid, who, what, since_epoch(mt["h"], mt["m"], now)))
            else:
                key = f"{rid}|{who}|{what}"
                first = seen.setdefault(key, now) if seen is not None else now
                out.append((rid, who, what, first))
    return out


def target(who, roles, session):
    """The role a wait names: by id, by "<project>-<id>" or by its name; None when it names none (the lead is not a guess)"""
    w = who.lower().lstrip("@")
    for r in roles:
        if w in (r["id"].lower(), f"{session}-{r['id']}".lower(), r["label"].lower().lstrip("⭐ ")):
            return r
    return None


def fyi_due(found, roles, session, panes):
    """[(receiver id, waiter id)]: a waiter with a Waiting line on a receiver that rests; the waiter's fyi to it is then delivered.
    panes: {role id: (pane, state, state_at, dieting)}"""
    out = []
    for rid, who, _what, _since in found:
        r = target(who, roles, session)
        p = panes.get(r["id"]) if r else None
        if r and r["id"] != rid and p and p[1] in ("idle", "done") and not p[3] and (r["id"], rid) not in out:
            out.append((r["id"], rid))
    return out


def settled(found, bad, roles, session, told):
    """True when nothing more will ever be said for these waits: every unreadable line and every wait on nobody was told once, every
    self-wait is ignored, every other wait was told TIMES times. Then the loop has nothing left to watch"""
    if not all(told.get(f"bad|{r}|{l}", [0])[0] for r, l in bad):
        return False
    for rid, who, what, since in found:
        times = told.get(f"{rid}|{who}|{what}|{int(since)}", [0, 0])[0]
        r = target(who, roles, session)
        if r and r["id"] == rid:
            continue
        if not (times >= TIMES if r else times):
            return False
    return True


def answered(replies, waiter, other, since):
    """True when `other` sent `waiter` something after `since`: the wait is answered, whatever the note still says.
    replies: [(at, from role id, to role id)] from the hand-off log and the waiter's inbox"""
    return any(frm == other and to == waiter and at > since for at, frm, to in replies)


def inbox_replies(inbox, waiters):
    """[(at, from, to)] of the action messages in the waiters' inboxes; a fyi is a note, not an answer"""
    out = []
    for rid in waiters:
        try:
            for i in inbox.ids(rid):
                m = inbox.message(rid, i)
                if m and m["kind"] == "action":
                    out.append((m["at"], m["from"], rid))
        except OSError:
            continue
    return out


def due(notes_dir, roles, session, panes, told, now, replies=()):
    """What to say now: ([(pane, text)], told). panes: {role id: (pane, state, state_at, dieting)};
    told: {key: [times, last]}, kept only for waits still written;
    replies: what roles sent each other [(at, from, to)]: a wait the other role answered after its time is not told"""
    out, keep = [], {}
    names = {r["id"]: r["label"] for r in roles}
    seen, bad = dict(told.get("_seen") or {}), []
    found = waits(notes_dir, now, seen, bad)
    keep["_seen"] = {k: v for k, v in seen.items() if any(f"{a}|{b}|{c}" == k for a, b, c, _ in found)}
    by_pane = {}                        # pane -> {key: value before}: put back when typing to it fails

    def told_now(key, val, pane):
        by_pane.setdefault(pane, {})[key] = told.get(key, [0, 0])
        keep[key] = val
    for rid, line in bad:               # the writer hears once that a line cannot be read
        key = f"bad|{rid}|{line}"
        keep[key] = told.get(key, [0, 0])
        p = panes.get(rid)
        if keep[key][0] or unready(p, now):
            continue
        out.append((p[0], f"(hivemux) Your note has a Waiting line I cannot read: {line!r}. Write it as: Waiting: <role> — <what> (since HH:MM)"))
        told_now(key, [1, now], p[0])
    for rid, who, what, since in found:
        key = f"{rid}|{who}|{what}|{int(since)}"
        times, last = told.get(key, [0, 0])
        keep[key] = [times, last]
        r = target(who, roles, session)
        if not r:                       # names nobody on the team: the writer hears once, not the lead
            p = panes.get(rid)
            if times or now - since < WAITED or unready(p, now):
                continue
            out.append((p[0], f"(hivemux) Your Waiting line names '{who}', who is not on the team: {what!r}. Name a role, or ask the person through the questions file."))
            told_now(key, [1, now], p[0])
            continue
        if r["id"] == rid or now - since < WAITED or times >= TIMES or now - last < AGAIN:
            continue
        if answered(replies, rid, r["id"], since):
            continue
        p = panes.get(r["id"])
        if unready(p, now):
            continue
        hm = time.strftime("%H:%M", time.localtime(since))
        to = f"{session}-{rid}"
        text = (f"(hivemux) {names.get(rid, rid)} ({to}) has been waiting since {hm} for: {what}. " +
                "If it is yours, do it or answer them with SendMessage; if it is not, tell them who it is for.")
        out.append((p[0], text))
        told_now(key, [times + 1, now], p[0])
    merged = {}                         # one message a pane: each typed prompt wakes it once
    for pane, text in out:
        merged[pane] = merged[pane] + "\n" + text[len("(hivemux) "):] if pane in merged else text
    keep["_undo"] = by_pane
    return list(merged.items()), keep
