"""Who waits on whom in a team: a role writes "Waiting: <role> — <what> (since 14:10)" in its notes, and when the
wait runs long while the other role rests, the other role is told. Read by code alone, so it costs no tokens until
someone is told. bin/hivemux-team runs it (waits-loop) while any such line is in the notes.
"""
import glob, os, re, time

WAIT_RE = re.compile(r"^\s*(?:[-*]\s*)?\**(?:Waiting|기다림)\s*:\**\s*(?P<who>.+?)(?:\s+-+\s+|\s*[—–]+\s*)(?P<what>.+?)\s*"
                     r"\((?:since\s*)?(?P<h>\d{1,2}):(?P<m>\d{2})(?:\s*[A-Za-z]{2,5}|\s*부터)?\)[.\s]*$", re.I)
WAITED = 15 * 60        # a wait this long is worth a word
RESTING = 10 * 60       # the other role rests this long first
UNREAD = 60 * 60        # or this long with an answer not read yet (a word scrolls it away)
AGAIN = 60 * 60         # between two words about the same wait
TIMES = 3               # words at most about one wait


def since_epoch(h, m, now):
    """Today's h:m, or yesterday's when that is still to come"""
    t = time.localtime(now)
    at = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, int(h), int(m), 0, 0, 0, -1))
    return at - 86400 if at > now + 60 else at


def waits(notes_dir, now):
    """[(waiter role id, who, what, since)] from every role's notes"""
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
            if mt and 0 <= int(mt["h"]) < 24 and 0 <= int(mt["m"]) < 60:
                out.append((rid, mt["who"].strip(" `*"), mt["what"].strip(), since_epoch(mt["h"], mt["m"], now)))
    return out


def target(who, roles, session):
    """The role a wait names: by id, by "<project>-<id>" or by its name; else the lead"""
    w = who.lower().lstrip("@")
    for r in roles:
        if w in (r["id"].lower(), f"{session}-{r['id']}".lower(), r["label"].lower().lstrip("⭐ ")):
            return r
    return next((r for r in roles if r["lead"]), None)


def due(notes_dir, roles, session, panes, told, now):
    """What to say now: ([(pane, text)], told). panes: {role id: (pane, state, state_at, dieting)};
    told: {key: [times, last]}, kept only for waits still written"""
    out, keep = [], {}
    names = {r["id"]: r["label"] for r in roles}
    for rid, who, what, since in waits(notes_dir, now):
        key = f"{rid}|{who}|{what}|{int(since)}"
        times, last = told.get(key, [0, 0])
        keep[key] = [times, last]
        r = target(who, roles, session)
        if not r or r["id"] == rid or now - since < WAITED or times >= TIMES or now - last < AGAIN:
            continue
        p = panes.get(r["id"])
        if not p or p[1] not in ("idle", "done") or p[3] or now - p[2] < (RESTING if p[1] == "idle" else UNREAD):
            continue
        hm = time.strftime("%H:%M", time.localtime(since))
        named = r["id"] if who.lower().lstrip("@") in (r["id"].lower(), f"{session}-{r['id']}".lower(), r["label"].lower().lstrip("⭐ ")) else ""
        to = f"{session}-{rid}"
        text = (f"(hivemux) {names.get(rid, rid)} ({to}) has been waiting since {hm} for: {what}. " +
                ("If it is yours, do it or answer them with SendMessage; if it is not, tell them who it is for."
                 if named else f"It names '{who}', who is not on the team: as the lead, answer them or pass it on."))
        out.append((p[0], text))
        keep[key] = [times + 1, now]
    merged = {}                         # one message a pane: each typed prompt wakes it once
    for pane, text in out:
        merged[pane] = merged[pane] + "\n" + text[len("(hivemux) "):] if pane in merged else text
    return list(merged.items()), keep
