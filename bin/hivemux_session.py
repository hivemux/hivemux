"""The newest id of a conversation. When Claude Code moves a conversation into a background job, the old transcript ends with
{"type":"continued-in","continuedInSessionId":<new>} and the new one carries on; resuming the old id would fork a dead copy.
CLI: hivemux_session.py newest <id> prints the last id of the chain (the id itself when nothing continues it)"""
import glob, json, os, re, sys

MAX_HOPS = 20


def transcript_of(sid, folder=""):
    """The transcript file of an id, "" if none; with `folder` only that projects/<dir>"""
    if not re.fullmatch(r"[A-Za-z0-9-]+", sid or ""):
        return ""
    bases = {os.path.expanduser("~/.claude"), os.environ.get("CLAUDE_CONFIG_DIR") or ""}
    for base in sorted(b for b in bases if b):
        hits = glob.glob(os.path.join(base, "projects", folder or "*", f"{sid}.jsonl"))
        if hits:
            return hits[0]
    return ""


def continued_in(sid):
    """The id this conversation was continued in, or "" """
    path = transcript_of(sid)
    if not path:
        return ""
    found = ""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"continued-in"' not in line or len(line) > 4096:   # a real record is short
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if rec.get("type") == "continued-in" and isinstance(rec.get("continuedInSessionId"), str):
                    found = rec["continuedInSessionId"]
    except OSError:
        return ""
    return found


def chain(sid):
    """sid and every id after it, oldest first; stops at a loop, a missing transcript or MAX_HOPS"""
    seen = [sid]
    start = transcript_of(sid)
    folder = os.path.basename(os.path.dirname(start)) if start else ""
    while folder and len(seen) <= MAX_HOPS:      # only inside the start's own project folder: never into another team's
        nxt = continued_in(seen[-1])
        if not nxt or nxt in seen or not transcript_of(nxt, folder):
            break
        seen.append(nxt)
    return seen


def newest_session(sid):
    return chain(sid)[-1] if sid else sid


def in_chain(older, sid):
    """True when sid is `older` itself or a later id of its chain (a pane that wrote `older` holds this conversation)"""
    return bool(older) and sid in chain(older)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "newest":
        print(newest_session(sys.argv[2]))
    else:
        sys.exit(2)
