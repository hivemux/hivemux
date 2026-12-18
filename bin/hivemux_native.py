"""Claude Code's own SendMessage to another session, made sure of: each one is written down when sent (PostToolUse hook)
and counted delivered once the message id shows in some transcript (the receiver's turn holds origin.msg_id). Not there
while the receiver has rested REST seconds: typed into its prompt with the id, up to TRIES times; then the sender is told.

  python3 hivemux_native.py record <pane>     (hook; the hook's input on stdin)
  python3 hivemux_native.py check             (bin/hivemux-reap auto, every few minutes)
"""
import glob, json, os, re, subprocess, sys, time

DATA = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "hivemux")
DIR = os.path.join(DATA, "native")
LOG = os.path.join(DATA, "native.log")
PROJECTS = os.environ.get("HIVEMUX_NATIVE_PROJECTS") or os.path.expanduser("~/.claude/projects")
REST = 180          # seconds the receiver rests without the message before it is typed again
GIVE_UP = 1800      # a receiver that cannot be found: the sender is told after this
TRIES = 2
INLINE = 300
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)


def tmux(*a):
    r = subprocess.run(["tmux", *a], capture_output=True, text=True, errors="replace")
    return r.stdout if r.returncode == 0 else ""


def log(line):
    try:
        with open(LOG, "a") as f:
            f.write(time.strftime("%F %T ") + line + "\n")
    except OSError:
        pass


def save(rec):
    os.makedirs(DIR, exist_ok=True)
    p = os.path.join(DIR, rec["id"] + ".json")
    with open(p + ".tmp", "w") as f:
        json.dump(rec, f, ensure_ascii=False)
    os.replace(p + ".tmp", p)


def drop(rec, why):
    for ext in (".json", ".md"):
        try:
            os.remove(os.path.join(DIR, rec["id"] + ext))
        except OSError:
            pass
    log(f"{why}\t{rec['id']}\t{rec['to']}\t{rec.get('summary', '')[:80]}")


def record(pane, hook):
    """From the hook's input: only a message that went to another session (it has a msg_id)"""
    res = hook.get("tool_response")
    if isinstance(res, str):
        try:
            res = json.loads(res)
        except ValueError:
            res = {}
    mid = (res or {}).get("msg_id") if isinstance(res, dict) else None
    inp = hook.get("tool_input") or {}
    to = inp.get("to") or inp.get("recipient") or ""
    if not mid or not re.fullmatch(r"[0-9a-fA-F-]{8,64}", mid) or not to or "*" in to:
        return
    body = str(inp.get("message") or "")
    rec = {"id": mid, "at": int(time.time()), "from_pane": pane, "to": to, "summary": str(inp.get("summary") or body)[:120], "tries": 0}
    save(rec)
    with open(os.path.join(DIR, mid + ".md"), "w") as f:
        f.write(body)


def got(line, mid):
    """A transcript line that is the receiver taking the message: Claude Code's peer message (origin.msg_id), or the
    prompt hivemux typed again "(msg <id>)". A line that only names the id (a grep, a tool result) is not"""
    try:
        d = json.loads(line)
    except ValueError:
        return False
    todo = [d]
    while todo:
        x = todo.pop()
        if isinstance(x, dict):
            o = x.get("origin")
            if isinstance(o, dict) and o.get("msg_id") == mid:
                return True
            todo += list(x.values())
        elif isinstance(x, list):
            todo += x
    if d.get("type") == "user":
        c = (d.get("message") or {}).get("content")
        text = c if isinstance(c, str) else " ".join(i.get("text", "") for i in c or [] if isinstance(i, dict) and i.get("type") == "text")
        return f"(msg {mid})" in text and "[hivemux] A message to you did not arrive" in text
    return False


def seen(mid, since):
    """The message became the receiver's: in some transcript written since it went out"""
    for f in glob.glob(os.path.join(PROJECTS, "**", "*.jsonl"), recursive=True):
        try:
            if os.path.getmtime(f) < since - 5:
                continue
            with open(f, errors="replace") as h:
                for line in h:
                    if mid in line and got(line, mid):
                        return True
        except OSError:
            pass
    return False


def receiver_pane(to):
    """The pane of the session a message went to: by the address of its Claude (uds:/…/<pid>.sock) or by its name
    (`claude -n <name>`, a team role's "<session>-<role>", the sidebar name)"""
    panes = {}
    for l in tmux("list-panes", "-a", "-F", "#{pane_id}\t#{pane_pid}\t#{session_name}\t#{@hivemux-role}\t#{@claude_name}").splitlines():
        f = (l.split("\t") + [""] * 5)[:5]
        panes[f[0]] = f
        if to in (f"{f[2]}-{f[3]}" if f[3] else "", f[4]):
            return f[0]
    m = re.search(r"/(\d+)\.sock$", to)
    pid = m.group(1) if m else ""
    if not pid:
        for l in subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True, errors="replace").stdout.splitlines():
            a = l.split()
            for i, w in enumerate(a[:-1]):
                if w in ("-n", "--name") and a[i + 1] == to and os.path.basename(a[1]) == "claude":
                    pid = a[0]
    by_pid = {f[1]: k for k, f in panes.items()}
    for _ in range(4):
        if not pid or pid in by_pid:
            break
        pid = subprocess.run(["ps", "-o", "ppid=", "-p", pid], capture_output=True, text=True, errors="replace").stdout.strip()
    return by_pid.get(pid, "")


def resting(pane):
    return tmux("show", "-pqv", "-t", pane, "@claude_state").strip() in ("done", "idle")


def name_of(pane):
    return (tmux("show", "-pqv", "-t", pane, "@hivemux-rolename").strip().replace("⭐ ", "")
            or tmux("display", "-p", "-t", pane, "#{session_name}").strip() or pane)


def tell(pane, text):
    from hivemux_type import type_in
    return bool(pane) and type_in(pane, text, free=True)


def check(now=None):
    now = now or time.time()
    for p in glob.glob(os.path.join(DIR, "*.json")):
        try:
            rec = json.load(open(p))
        except (OSError, ValueError):
            continue
        if seen(rec["id"], rec["at"]):
            drop(rec, "delivered" if not rec["tries"] else f"delivered after {rec['tries']} retype")
            continue
        pane = receiver_pane(rec["to"])
        if not pane:
            if now - rec["at"] > GIVE_UP:
                tell(rec["from_pane"], f"[hivemux] Could not confirm that {rec['to']} got your message \"{rec['summary'][:80]}\" (no such session found). Send it again if it still matters.")
                drop(rec, "receiver not found")
            continue
        if tmux("display", "-p", "-t", pane, "#{pane_current_command}").strip() != "claude":
            if now - rec["at"] > GIVE_UP:       # an API (Agent SDK) pane: no prompt to type into, nothing said
                drop(rec, "receiver not a Claude Code pane")
            continue
        if not resting(pane):
            rec.pop("rest_since", None)
            save(rec)
            continue
        rec.setdefault("rest_since", int(now))
        if now - rec["rest_since"] < REST or now - rec.get("typed_at", rec["at"]) < REST:
            save(rec)
            continue
        if rec["tries"] >= TRIES:
            tell(rec["from_pane"], f"[hivemux] {rec['to']} has not taken your message \"{rec['summary'][:80]}\" after {TRIES} tries. Check that session.")
            drop(rec, "stuck")
            continue
        body = open(os.path.join(DIR, rec["id"] + ".md"), errors="replace").read() if os.path.exists(os.path.join(DIR, rec["id"] + ".md")) else rec["summary"]
        one = "\n" not in body.strip() and len(body) <= INLINE
        text = (f"[hivemux] A message to you did not arrive (msg {rec['id']}), from {name_of(rec['from_pane'])}: "
                + (body.strip() if one else f"read {os.path.join(DIR, rec['id'] + '.md')}"))
        if tell(pane, text):
            rec["tries"] += 1
            rec["typed_at"] = int(now)
            rec.pop("rest_since", None)
            log(f"retyped\t{rec['id']}\t{rec['to']}\t{pane}")
        save(rec)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["record"] and len(a) == 2:
        try:
            record(a[1], json.load(sys.stdin))
        except ValueError:
            pass
    elif a[:1] == ["check"]:
        if glob.glob(os.path.join(DIR, "*.json")):
            check()
    else:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
