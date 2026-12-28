"""The public side of the Remote seam (docs/remote-seam.md): what `hivemux-office --team-api --remote [--only a,b]` may show.
No relay, keys or accounts here; the paid add-on gives the project list and reads the answers."""
import fcntl
import hashlib
import json
import os
import re
import time

import hivemux_logs

# What a project's detail never carries over a remote link, and the fields that change on every call (not part of `rev`)
DROP = {"folder", "ssh", "nav", "marks"}
REMOTE_VOLATILE = {"checked", "now", "ago", "age", "elapsed", "call", "call_id", "ts"}
# Text the people on the team wrote: kept as written (core cannot know what a note means)
FREE = {"now", "next", "body", "full", "text", "head", "title", "summary", "note", "say", "desc", "description", "message", "goal", "prompt",
        "label", "reason", "why", "name", "question", "answer", "reply", "detail", "last", "status", "role", "id", "kind", "model"}
# Text fields the phone gets: any path in them is project-relative or the name with the PC-only marker
TEXT = FREE - {"id", "kind", "model", "status", "role", "name"}
# Allow-list of `post` actions under --remote: a new verb stays closed until it is listed here
POST_ALLOW = {"question/answer", "question/done", "reply/ask", "reply/done", "reply/seen", "reply/new", "reply/reopen", "watch/stop", "deploy/close", "notify", "lead/message"}
_ABS = re.compile(r"(?<![\w.])(?:/(?:Users|home|private|var|tmp|opt|Volumes|etc|usr)|~)/[^\s'\"`)\]>,;]*")


def parse(argv):
    """argv after --team-api -> (remote, only or None, rest). --remote must come first; --only a,b right after it"""
    remote, only, rest = False, None, list(argv)
    if rest[:1] == ["--remote"]:
        remote = True
        rest = rest[1:]
        only = []
        if rest[:1] == ["--only"] and len(rest) >= 2:
            only = [n for n in rest[1].split(",") if n]
            rest = rest[2:]
    return remote, only, rest


def refuse(say="No such project"):
    return {"ok": False, "say": say}


def _rel(value, folder):
    """An absolute path inside the project folder as a relative one; any other absolute path is removed"""
    if isinstance(value, str):
        value = _SCHEME.sub(_unscheme, value).lstrip()
    if not (isinstance(value, str) and (value.startswith("/") or value == "~" or value.startswith("~/"))):
        return value
    value = os.path.expanduser(value)
    if folder:
        root = os.path.realpath(folder)
        real = os.path.realpath(value)
        if real == root:
            return "."
        if real.startswith(root + os.sep):
            return os.path.relpath(real, root)
    return ""


PC_ONLY = "pc-only:"
_NOT = r"[^\s,;()'\"`\]\[]"
_TAIL = _NOT + r"*(?<![.:!?])"
_ABS_PARTS = [r"(?:~|/(?:Users|home|private|Volumes))/" + _TAIL,
              r"(?<!\w>)(?:~/|/)" + _NOT + r"+\.(?:html?|md|png|jpe?g|gif|webp|svg|pdf|txt|json|csv)\b"]


def _bare_re(folder=""):
    """Absolute paths in free text: the home and volume folders, any file with a document extension, and the project's own folder"""
    parts = list(_ABS_PARTS)
    if folder:
        tops = sorted({os.path.abspath(folder), os.path.realpath(folder)}, key=len, reverse=True)
        parts.insert(0, "(?:" + "|".join(re.escape(r) for r in tops) + ")(?:/" + _TAIL + ")?")
    return re.compile(r"(?<![\w.:/\]-])(" + "|".join(parts) + ")", re.I)


# file:///p, file:/p, file://localhost/p, image:///p, image://Users/p, image:~/p: the scheme goes, the path alone goes on to the scrub
_SCHEME = re.compile(r"(?<![\w/])(?:file|image):(?:(?=/[^/]|~/)|//localhost(?=/)|//(?=/|~/)|//(?=(?:Users|home|private|Volumes)/))", re.I)


def _unscheme(m):
    s = m.string
    root = "/" if re.match(r"(?:Users|home|private|Volumes)/", s[m.end():m.end() + 9]) else ""
    return (" " if m.start() and s[m.start() - 1] == ":" else "") + root     # after a ':' a space keeps the path from hiding behind it


_CODE = re.compile(r"(`[^`\n]*`)")
_LINK = re.compile(r"\[([^\]\n]*)\]\(([^)\n]*)\)")


def _links(text, folder):
    """The target of a markdown link `[name](path)` in a question or answer body: an absolute path becomes project-relative, or outside the project the PC_ONLY marker (the label stays)"""
    text = _SCHEME.sub(_unscheme, text)
    def one(m):
        raw = m.group(2).strip()
        rel = _rel(raw, folder)
        # outside the project: the label stays with a marker the page words ("PC only"); the file is never served
        return "[%s](%s)" % (m.group(1), rel or PC_ONLY) if raw else m.group(0)
    text = _LINK.sub(one, text)
    # a bare absolute path in the text (chips come from these too): project-relative, or the name with the marker;
    # inside a `code span` the marker link would show as literal text, so there the name alone stays
    def bare(m, code=False):
        rel = _rel(m.group(1), folder)
        name = os.path.basename(m.group(1).rstrip("/")) or "folder"
        return rel if rel else (name if code else "[%s](%s)" % (name, PC_ONLY))
    pat = _bare_re(folder)
    return "".join(pat.sub(lambda m: bare(m, True), p) if p.startswith("`") and len(p) > 1 else pat.sub(bare, p)
                   for p in _CODE.split(text))


def _walk(x, folder, key=""):
    if isinstance(x, dict):
        return {k: _walk(v, folder, k) for k, v in x.items() if k not in DROP}
    if isinstance(x, list):
        return [_walk(v, folder, key) for v in x]
    if isinstance(x, str) and key in TEXT:
        return _links(x, folder)
    if isinstance(x, str) and key not in FREE:
        return _rel(x, folder)
    return x


def say_clean(text):
    """A message with no path in it"""
    return _ABS.sub("", str(text)).strip()


def scrub_state(out, only):
    """The state answer for a remote link: only the enabled projects, no folder, ssh, nav or marks, no absolute path in a field"""
    folder = ((out.get("project") or {}) or {}).get("folder", "")
    projects = [{k: v for k, v in p.items() if k not in DROP} for p in out.get("projects", []) if p.get("name") in only]
    res = {k: v for k, v in out.items() if k not in DROP | {"projects", "project", "templates"}}
    res["projects"] = projects
    res["templates"] = [{k: v for k, v in t.items() if k != "path"} for t in out.get("templates", [])]
    res["project"] = _walk(out["project"], folder) if out.get("project") else None
    return res


def _strip_volatile(x):
    if isinstance(x, dict):
        return {k: _strip_volatile(v) for k, v in x.items() if k not in REMOTE_VOLATILE}
    if isinstance(x, list):
        return [_strip_volatile(v) for v in x]
    return x


def rev(out):
    """A hash of the answer without its clock-like fields: equal for an unchanged team"""
    body = json.dumps(_strip_volatile(out), sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(body.encode()).hexdigest()[:12]


def clean_answer(out, folder=""):
    """`say` with no path; relative paths inside the project for fields that carry one"""
    if not isinstance(out, dict):
        return out
    res = _walk(out, folder)
    if "say" in res:
        res["say"] = say_clean(out.get("say", ""))
    return res


RID_MAX = 500
RID_KEEP = 24 * 3600
_NOISE = re.compile("[\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff]")


def dev_label(x):
    """A device label as text for a ledger column: no control or direction characters, at most 40"""
    return _NOISE.sub("", str(x or "")).strip()[:40]


VIAS = ("remote", "remote-voice")         # an unknown `via` is ignored: no ledger line


def log_post(folder, dev, action, project, ok, now=None, via="remote"):
    """One line of <team>/.hivemux/remote.log: epoch TAB dev TAB action TAB project TAB ok (a ledger, moved by year);
    a voice post adds a sixth column, `voice`"""
    d = os.path.join(folder, ".hivemux")
    if not os.path.isdir(d):
        return
    line = "\t".join([str(int(now or time.time())), dev_label(dev), _NOISE.sub("", str(action))[:40], _NOISE.sub("", str(project))[:80], "1" if ok else "0"] + (["voice"] if via == "remote-voice" else []))
    try:
        with open(os.path.join(d, "remote.log.lock"), "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            hivemux_logs.append(os.path.join(d, "remote.log"), line)
    except OSError:
        pass


def guarded(folder, action, req, run, now=None):
    """`post` with the phone's fields (docs/remote-seam.md §3): `via` writes a ledger line, `rid` makes a retry act once.
    The kept result is keyed by (action, project, rid) with a hash of the rest of the body: the same rid with anything else
    is refused (rid-reused), never answered with the earlier result. Without `via` and `rid` it is just run()"""
    via = req.get("via") in VIAS
    rid = str(req["rid"])[:64] if isinstance(req.get("rid"), str) and req["rid"] else ""
    if not (via or rid) or not folder or not os.path.isdir(os.path.join(folder, ".hivemux")):
        return run()
    project = str(req.get("project", ""))
    now = int(now or time.time())
    d = os.path.join(folder, ".hivemux")
    body = {k: v for k, v in req.items() if k not in ("via", "dev", "rid")}
    h = hashlib.sha1(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    res = None
    with open(os.path.join(d, "remote-rid.lock"), "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)            # held across run(): two posts with one rid never both act
        path, kept = os.path.join(d, "remote-rid.json"), {}
        if rid:
            try:
                with open(path, encoding="utf-8") as f:
                    kept = {k: v for k, v in json.load(f).items() if isinstance(v, dict) and now - int(v.get("at", 0)) < RID_KEEP}
            except (OSError, ValueError, AttributeError):
                kept = {}
            hit = kept.get(rid)
            if hit:
                same = hit.get("key") == [action, project] and hit.get("h") == h
                res = hit.get("result") if same else {"ok": False, "say": "rid-reused"}
        if res is None:
            res = run()
            if rid:
                for old in sorted(kept, key=lambda k: kept[k].get("at", 0))[:max(0, len(kept) + 1 - RID_MAX)]:
                    del kept[old]                 # cap: drop the oldest
                kept[rid] = {"at": now, "key": [action, project], "h": h, "result": res}
                try:
                    with open(path + ".tmp", "w", encoding="utf-8") as f:
                        json.dump(kept, f, ensure_ascii=False)
                    os.replace(path + ".tmp", path)
                except OSError:
                    pass
    if via:
        log_post(folder, req.get("dev"), action, project, isinstance(res, dict) and res.get("ok"), now, req.get("via"))
    return res
