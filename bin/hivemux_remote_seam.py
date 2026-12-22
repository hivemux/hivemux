"""The public side of the Remote seam (docs/remote-seam.md): what `hivemux-office --team-api --remote [--only a,b]` may show.
No relay, keys or accounts here; the paid add-on gives the project list and reads the answers."""
import hashlib
import json
import os
import re

# What a project's detail never carries over a remote link, and the fields that change on every call (not part of `rev`)
DROP = {"folder", "ssh", "nav", "marks"}
REMOTE_VOLATILE = {"checked", "now", "ago", "age", "elapsed", "call", "call_id", "ts"}
# Text the people on the team wrote: kept as written (core cannot know what a note means)
FREE = {"body", "full", "text", "head", "title", "summary", "note", "say", "desc", "description", "message", "goal", "prompt",
        "label", "reason", "why", "name", "question", "answer", "reply", "detail", "last", "status", "role", "id", "kind", "model"}
# Allow-list of `post` actions under --remote: a new verb stays closed until it is listed here
POST_ALLOW = {"question/answer", "question/done", "reply/ask", "reply/done", "reply/reopen", "watch/stop", "deploy/close", "notify", "lead/message"}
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


def _walk(x, folder, key=""):
    if isinstance(x, dict):
        return {k: _walk(v, folder, k) for k, v in x.items() if k not in DROP}
    if isinstance(x, list):
        return [_walk(v, folder, key) for v in x]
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
