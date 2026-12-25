"""Who owns a leftover process: the keep record, the subagent process ledger, and when a subagent has ended.

DATA/keep.tsv         pid, start, why, at     kept on purpose (`hivemux keep`); pid + start is one process, a reused pid is not kept
DATA/agent-procs.tsv  pid, start, pgid, agent_id, parent transcript, CLAUDE_PID, at     what a subagent's Bash started in the background
TEAM/watch-adds.log   at, name, mode, replaces, shown     one line per `watch add`: linked | new | shown-not-linked | none (see watch_added)
"""
import fcntl, json, os, time


def _data():
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "hivemux")


def _read(name):
    try:
        with open(os.path.join(_data(), name)) as f:
            return [l.rstrip("\n").split("\t") for l in f if l.strip()]
    except OSError:
        return []


def _append(name, row):
    os.makedirs(_data(), exist_ok=True)
    with open(os.path.join(_data(), name), "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)           # the same lock the pruning takes: no row is lost between its read and its write
        f.write("\t".join(str(x).replace("\t", " ").replace("\n", " ") for x in row) + "\n")


def _at(line):
    try:
        return float(line.split("\t")[-1])
    except ValueError:
        return 0.0


def prune(live, since=None):
    """Drop the rows whose process is gone (live: set of (pid, start)). Both files only ever grew; a row of a dead process
    cannot match anything again, since pid + start is one process. A row written in the second of `since` or later (rows carry whole seconds; the time the live set
    was read) stays: its process may have started after the snapshot. Returns how many rows went"""
    gone = 0
    for name in ("keep.tsv", "agent-procs.tsv"):
        path = os.path.join(_data(), name)
        try:
            with open(path, "r+") as f:
                fcntl.flock(f, fcntl.LOCK_EX)
                rows = [l for l in f.read().splitlines() if l.strip()]
                alive = [l for l in rows if tuple(l.split("\t")[:2]) in live or (since is not None and _at(l) >= int(since))]
                if len(alive) == len(rows):
                    continue
                gone += len(rows) - len(alive)
                f.seek(0)
                f.truncate()
                f.write("".join(l + "\n" for l in alive))
        except OSError:
            pass
    return gone


def keep_add(pid, start, why=""):
    _append("keep.tsv", [pid, start, why, int(time.time())])


def kept(pid, start):
    return any(r[0] == str(pid) and r[1] == start for r in _read("keep.tsv") if len(r) >= 2)


def ledger_add(pid, start, pgid, agent_id, transcript, claude_pid):
    _append("agent-procs.tsv", [pid, start, pgid, agent_id, transcript, claude_pid, int(time.time())])


def ledger():
    """[{pid, start, pgid, agent, transcript, claude}] / 장부"""
    return [{"pid": int(r[0]), "start": r[1], "pgid": int(r[2] or 0), "agent": r[3], "transcript": r[4], "claude": int(r[5] or 0)}
            for r in _read("agent-procs.tsv") if len(r) >= 6 and r[0].isdigit()]


def ledgered(pid, start, rows=None):
    """rows: the ledger already read, when asked for many processes in a row"""
    return any(r["pid"] == pid and r["start"] == start for r in (ledger() if rows is None else rows))


def agent_ended(agent, transcript):
    """The subagent is done: its meta says finished, or the parent transcript has a task notice saying it was killed"""
    base = transcript[:-6] if transcript.endswith(".jsonl") else transcript
    try:
        with open(os.path.join(base, "subagents", f"agent-{agent}.meta.json")) as f:
            if json.load(f).get("finished"):
                return True
    except (OSError, ValueError):
        pass
    try:
        stamp = (agent, transcript, os.stat(transcript).st_mtime_ns)
    except OSError:
        return False
    if stamp not in _KILLED:                    # the transcript is read again only when it has changed
        try:
            with open(transcript, errors="replace") as f:
                found = any(agent in l and "<status>killed</status>" in l for l in f)
        except OSError:
            return False
        if len(_KILLED) > 500:
            _KILLED.clear()
        _KILLED[stamp] = found
    return _KILLED[stamp]


_KILLED = {}


def open_watch_fails(team_dir, skip=()):
    """[(name, how, line)] of this team's watches with an open fail / not-yet (team_dir = the team's .hivemux folder; nothing of another team) / 열린 실패"""
    d, out = os.path.join(team_dir, "watches"), []
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return out
    for f in names:
        if not f.endswith(".json") or f[:-5] in skip:
            continue
        try:
            with open(os.path.join(d, f), encoding="utf-8") as fh:
                w = json.load(fh)
        except (OSError, ValueError):
            continue
        how = (w.get("last") or {}).get("how", "") if isinstance(w, dict) else ""
        if isinstance(w, dict) and (w.get("fail_since") or how in ("fail", "not-yet")) and how != "replaced":
            out.append((f[:-5], how if how in ("fail", "not-yet") else "fail", " ".join(str((w.get("last") or {}).get("line") or w.get("fail_line") or "").split())[:100]))
    return out


def watch_added(team_dir, name, replaces="", new=False):
    """Call after a watch is added: records how it was added and returns the lines to print (it still went through).
    --replaces <old>, or a re-add of the same name that still carries an open fail = linked; --new = new; else the open fails shown are recorded as shown-not-linked / 추가한 방식을 적고 안내 줄을 돌려준다
    A re-add keeps fail_since but resets last, so a same-name not-yet alone is no longer visible here."""
    opened = open_watch_fails(team_dir)
    same = any(n == name for n, _, _ in opened)
    shown = [] if replaces or new or same else [o for o in opened if o[0] != name]
    mode = "linked" if replaces or same else "new" if new else "shown-not-linked" if shown else "none"
    _append_at(os.path.join(team_dir, "watch-adds.log"), [int(time.time()), name, mode, replaces, ",".join(n for n, _, _ in shown)])
    if not shown:
        return []
    return ["Open failing checks in this team (the watch was added anyway):"] + [f"  {n} — {how}: {line}   → --replaces {n}" for n, how, line in shown] + [
        "If this check replaces one of them, add it with --replaces <name>; if it is a new check, with --new."]


def _append_at(path, row):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.write("\t".join(str(x).replace("\t", " ").replace("\n", " ") for x in row) + "\n")
