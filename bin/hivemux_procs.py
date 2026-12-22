"""Who owns a leftover process: the keep record, the subagent process ledger, and when a subagent has ended.

DATA/keep.tsv         pid, start, why, at     kept on purpose (`hivemux keep`); pid + start is one process, a reused pid is not kept
DATA/agent-procs.tsv  pid, start, pgid, agent_id, parent transcript, CLAUDE_PID, at     what a subagent's Bash started in the background
"""
import json, os, time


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
        f.write("\t".join(str(x).replace("\t", " ").replace("\n", " ") for x in row) + "\n")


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


def ledgered(pid, start):
    return any(r["pid"] == pid and r["start"] == start for r in ledger())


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
        with open(transcript, errors="replace") as f:
            return any(agent in l and "<status>killed</status>" in l for l in f)
    except OSError:
        return False
