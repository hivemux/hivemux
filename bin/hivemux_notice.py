"""Notices: the channel an extension uses to tell hivemux something about a project, when it happens (no one asks, nothing polls).
공지: 확장이 프로젝트에 대해 일어난 일을 hivemux 에 알리는 통로 (아무도 묻지 않고, 돌아가며 확인하는 것도 없다).

  hivemux notice <name> <folder> [--ask] [--text TEXT]   put it (replaces that extension's notice for the folder)
  hivemux notice <name> <folder> --clear                 take it away
<name> is the extension, <folder> the project's absolute folder. --ask: it waits for the person (a mark that stands out).
The sidebar redraws at once and shows a small mark by the project's name. Kept in one JSON file per extension, so it
survives a tmux restart. An extension does not care whether this hivemux has the command: a failure changes nothing.
Unknown keys are ignored when read, so either side may be newer.
<name> 은 확장, <folder> 는 프로젝트의 절대 폴더. --ask: 사람을 기다린다 (눈에 띄는 기호). 사이드바가 바로 다시 그려
프로젝트 이름 옆에 작은 기호를 보인다. 확장마다 JSON 파일 하나라 tmux 를 다시 띄워도 남는다. 확장은 이 hivemux 에 이
명령이 있는지 신경 쓰지 않는다: 실패해도 달라지는 것은 없다. 읽을 때 모르는 키는 무시하므로 어느 쪽이 새로워도 된다.
"""
import json, os, re, time

DIR = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "hivemux", "notices")
NAME = re.compile(r"^[a-z][a-z0-9-]*$")
MAX_TEXT, MAX_FOLDERS, LIFE = 160, 200, 7 * 86400
_CACHE = {}


def _file(name):
    return os.path.join(DIR, name + ".json")


def _read(name):
    try:
        with open(_file(name)) as f:
            o = json.load(f)
        return o if isinstance(o, dict) else {}
    except (OSError, ValueError):
        return {}


def put(name, folder, text="", ask=False):
    """True when written / 썼으면 True"""
    if not NAME.match(name or "") or not os.path.isabs(folder or ""):
        return False
    folder = os.path.realpath(folder)
    cur = _read(name)
    now = time.time()
    cur = {k: v for k, v in cur.items() if isinstance(v, dict) and now - v.get("at", 0) < LIFE}
    cur[folder] = {"ask": bool(ask), "text": " ".join(str(text).split())[:MAX_TEXT], "at": now}
    for k in sorted(cur, key=lambda k: cur[k].get("at", 0))[:-MAX_FOLDERS]:
        del cur[k]
    return _write(name, cur)


def clear(name, folder):
    if not NAME.match(name or "") or not os.path.isabs(folder or ""):
        return False
    cur = _read(name)
    cur.pop(os.path.realpath(folder), None)
    return _write(name, cur)


def _write(name, obj):
    try:
        os.makedirs(DIR, exist_ok=True)
        tmp = _file(name) + ".%d.tmp" % os.getpid()
        with open(tmp, "w") as f:
            json.dump(obj, f)
        os.replace(tmp, _file(name))
        return True
    except OSError:
        return False


def load():
    """{real folder: {"ask": bool, "text": str, "from": [extension names]}}; one stat per file when nothing changed
    {실제 폴더: {...}}. 바뀐 것이 없으면 파일마다 stat 한 번"""
    out, now = {}, time.time()
    try:
        names = [n[:-5] for n in os.listdir(DIR) if n.endswith(".json") and NAME.match(n[:-5])]
    except OSError:
        return out
    for n in names:
        try:
            m = os.stat(_file(n)).st_mtime_ns
        except OSError:
            continue
        if _CACHE.get(n, (None,))[0] != m:
            _CACHE[n] = (m, _read(n))
        for folder, v in _CACHE[n][1].items():
            if not isinstance(v, dict) or now - v.get("at", 0) >= LIFE:
                continue
            o = out.setdefault(folder, {"ask": False, "text": "", "from": []})
            o["ask"] = o["ask"] or bool(v.get("ask"))
            o["text"] = o["text"] or str(v.get("text") or "")
            o["from"].append(n)
    return out
