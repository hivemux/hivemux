"""Pages of installed extensions for a project (bin/hivemux: extensions). Each hivemux-<name> is asked
"hivemux-<name> page <project folder>" and answers with lines of label<TAB>address, an address on this
computer only (http://127.0.0.1:<port>/ or http://localhost:<port>/). The team page shows a tab for each that
opens it. An extension that is slow, missing, failing or answers something else adds nothing.
"""
import json
import os
import re
import select
import signal
import subprocess
import time

WAIT = 2.0          # seconds the extensions get to answer, all together
MENU_WAIT = 0.5     # seconds the extensions get to answer a menu, all together
MENU_MAX = 9        # items in all
MAX = 5             # pages in all
LOCAL = re.compile(r"^http://(127\.0\.0\.1|localhost):(\d{1,5})/\S*$")


def _env(here):
    """The environment an extension is asked in: where hivemux's files are, and the screen's language (HIVEMUX_LANG, as the
    office has it) so what it answers (labels, notes) is in the person's language
    확장에게 묻는 환경: hivemux 파일 위치와 화면 언어 (HIVEMUX_LANG, 사무실이 아는 대로). 답 (이름, 설명) 이 사람의 언어로 나오게"""
    env = dict(os.environ, HIVEMUX_BIN=here)
    if not env.get("HIVEMUX_LANG"):
        try:
            import hivemux_i18n
            r = subprocess.run(["tmux", "show", "-gqv", "@hivemux-lang"], capture_output=True, text=True, timeout=2, stdin=subprocess.DEVNULL)
            env["HIVEMUX_LANG"] = hivemux_i18n.norm(r.stdout.strip())
        except Exception:
            pass
    return env


def parse(out):
    """An extension's answer -> [(label, address)]; lines that are not label<TAB>local address are left out"""
    got = []
    for ln in out.splitlines():
        f = ln.split("\t")
        if len(f) != 2:
            continue
        label = "".join(c for c in f[0] if c.isprintable()).strip()[:40]
        url = f[1].strip()
        m = LOCAL.match(url)
        if label and m and 1 <= int(m.group(2)) <= 65535:
            got.append((label, url))
    return got


def pages(folder, wait=WAIT):
    """[(label, address)] the installed extensions give for project folder `folder`; whatever goes wrong gives []"""
    here = os.path.dirname(os.path.realpath(__file__))
    env = _env(here)
    procs = []
    for _name, path in installed(wait):
        try:
            procs.append(subprocess.Popen([path, "page", folder], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                          stdin=subprocess.DEVNULL, text=True, env=env, start_new_session=True))
        except OSError:
            pass
    end, got = time.time() + wait, []
    for p in procs:
        try:
            out, _ = p.communicate(timeout=max(0.05, end - time.time()))
        except subprocess.TimeoutExpired:
            # its whole session: a child of it could keep the answer open
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            p.communicate()
            continue
        if p.returncode == 0:
            got += parse(out)
    return got[:MAX]


# ── the office: what installed extensions show there / 사무실: 설치된 확장이 거기 보이는 것 ──────────────────
# Each hivemux-<name> is asked "hivemux-<name> office" while an office page is open (bin/hivemux-office: Extensions)
# and answers with one JSON object, every key optional:
#   label    the name of its page in the office's nav (Office, Team, Docs, ...)
#   page     an HTML file of its own, shown under that nav in a sandboxed frame: its scripts run, but with no origin
#            (Origin null), so it cannot use the office's API; it is handed {type: "hivemux", data, lang, dark, project: {name, folder}, tokens: {"--bg": ...}} by
#            postMessage when it opens and whenever the office asks again
#   marks    [{folder, label, id?}] projects (their absolute folders) the extension works on, with a short label (14 characters,
#            e.g. "Autopilot"): the office shows it beside the project in every project picker. With an id (the repository's:
#            bin/hivemux_repo.py) the mark goes to the project whose repository has that id, wherever its folder is
#   data     anything, handed to the page as it is
# A page cannot call anything itself (no origin, no network). To do something (answer a question in an inbox, switch a
# setting) it posts {type: "hivemux-act", id, req: {...}} to the office, which runs `hivemux-<name> act` with req as one JSON
# object on stdin; the extension answers one JSON object on stdout (it decides what it allows), and the page gets
# {type: "hivemux-result", id, result} back; the office then asks for fresh data at once
#   annexes  small offices in the wood behind the building: [{id, name, on, load 0-1, jobs, note, floors 1|2}]
#   away     Claudes whose work runs in one of them: [{pane (tmux pane id), annex (its id), what, since (seconds)}]
# An extension tells hivemux something about a project when it happens, never asked: `hivemux notice <name> <folder>
# [--ask] [--text T]` puts a small mark by the project in the sidebar (? with --ask: it waits for the person), `--clear`
# takes it away (bin/hivemux_notice.py). A hivemux without the command, or a failing call, changes nothing: ignore the result.
# 확장은 일이 생겼을 때 프로젝트에 대해 hivemux 에 알린다 (묻는 쪽은 없다): `hivemux notice <이름> <폴더> [--ask] [--text T]`
# 는 사이드바의 그 프로젝트 옆에 작은 기호를 달고 (--ask 면 ?: 사람을 기다림), `--clear` 는 뗀다. 이 명령이 없는 hivemux 나
# 실패한 호출은 아무것도 바꾸지 않는다: 결과는 무시한다.
# Every call to an extension has HIVEMUX_LANG (en, ko, ...) in its environment: answer in that language.
# An extension that is slow, missing, failing or answers something else shows nothing.
# 각 hivemux-<이름> 에 사무실 페이지가 열려 있는 동안 "hivemux-<이름> office" 를 묻는다 (bin/hivemux-office: Extensions).
# 답은 JSON 객체 하나, 키는 모두 없어도 된다:
#   label    사무실 메뉴 (사무실, 팀, 문서, ...) 에 넣을 자기 페이지의 이름
#   page     자기 HTML 파일. 그 메뉴 아래 샌드박스 프레임에 보인다: 스크립트는 돌지만 출처가 없어 (Origin null)
#            사무실 API 를 못 쓴다. 열릴 때와 사무실이 다시 물을 때마다 postMessage 로 {type: "hivemux", data, lang, dark} 를 받는다
#   data     무엇이든. 그대로 페이지에 건넨다
# 페이지는 스스로 아무것도 부를 수 없다 (출처 없음, 네트워크 없음). 무언가 하려면 (받은함의 질문에 답하기, 설정 바꾸기)
# {type: "hivemux-act", id, req: {...}} 를 사무실에 보낸다. 사무실은 `hivemux-<이름> act` 를 돌려 req 를 JSON 객체 하나로
# stdin 에 준다. 확장은 JSON 객체 하나를 stdout 으로 답한다 (무엇을 허용할지는 확장이 정한다). 페이지는
# {type: "hivemux-result", id, result} 를 돌려받고, 사무실은 바로 새 자료를 묻는다
#   annexes  건물 뒤 숲 속 작은 사무실: [{id, name, on, load 0-1, jobs, note, floors 1|2}]
#   away     그 건물에서 일이 도는 Claude: [{pane (tmux 창 id), annex (건물 id), what, since (초)}]
# 느리거나, 없거나, 실패하거나, 다른 것을 답하는 확장은 아무것도 보이지 않는다.
OFFICE_WAIT = 2.0
ANNEXES = 8         # in all, from every extension / 모든 확장을 합쳐
AWAY = 64
MARKS = 200         # projects an extension may mark / 확장이 표시할 수 있는 프로젝트
DATA_MAX = 512 * 1024
NAME = re.compile(r"^[a-z][a-z0-9-]*$")
ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
PANE = re.compile(r"^%\d{1,6}$")


def installed(wait=WAIT):
    """[(name, path)] of the installed extensions; [] when hivemux does not answer / 설치된 확장. hivemux 가 답하지 않으면 []"""
    here = os.path.dirname(os.path.realpath(__file__))
    try:
        found = subprocess.run([os.path.join(here, "hivemux"), "extensions"], capture_output=True, text=True,
                               timeout=wait, stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    out = []
    for ln in found.splitlines():
        name, _, path = ln.partition("\t")
        if NAME.match(name) and path:
            out.append((name, path))
    return out


def _text(v, n):
    return "".join(c for c in str(v if v is not None else "") if c.isprintable()).strip()[:n]


def _num(v, lo, hi):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return lo
    return lo if x != x else max(lo, min(hi, x))


def clean_office(o):
    """An extension's answer -> what the office takes from it, or None / 확장의 답 -> 사무실이 받는 것, 아니면 None"""
    if not isinstance(o, dict):
        return None
    out = {"label": _text(o.get("label"), 24), "page": "", "data": o.get("data"), "annexes": [], "away": [], "marks": []}
    for m in o.get("marks") if isinstance(o.get("marks"), list) else []:
        if isinstance(m, dict) and isinstance(m.get("folder"), str) and os.path.isabs(m["folder"]) and _text(m.get("label"), 14) and len(out["marks"]) < MARKS:
            out["marks"].append({"folder": m["folder"], "label": _text(m.get("label"), 14), "id": _text(m.get("id"), 200)})
    page = o.get("page")
    if isinstance(page, str) and os.path.isabs(page) and page.endswith(".html") and os.path.isfile(page) and out["label"]:
        out["page"] = page
    try:
        if len(json.dumps(out["data"])) > DATA_MAX:
            out["data"] = None
    except (TypeError, ValueError):
        out["data"] = None
    ids = set()
    for a in o.get("annexes") if isinstance(o.get("annexes"), list) else []:
        if not isinstance(a, dict) or not ID.match(str(a.get("id", ""))) or a["id"] in ids or len(out["annexes"]) >= ANNEXES:
            continue
        ids.add(a["id"])
        out["annexes"].append({"id": a["id"], "name": _text(a.get("name"), 40) or a["id"], "on": a.get("on") is True,
                               "load": _num(a.get("load"), 0, 1), "jobs": int(_num(a.get("jobs"), 0, 999)),
                               "note": _text(a.get("note"), 120), "floors": 2 if a.get("floors") == 2 else 1})
    for w in o.get("away") if isinstance(o.get("away"), list) else []:
        if isinstance(w, dict) and PANE.match(str(w.get("pane", ""))) and w.get("annex") in ids and len(out["away"]) < AWAY:
            out["away"].append({"pane": w["pane"], "annex": w["annex"], "what": _text(w.get("what"), 80),
                                "since": int(_num(w.get("since"), 0, 10 ** 7))})
    return out


ACT_WAIT, ACT_IN, ACT_OUT = 20.0, 64 * 1024, 512 * 1024


# Items in a project's right-click menu (the sidebar's, the office's): `hivemux-<name> menu <folder>` prints
# label<TAB>on|off|-<TAB>command lines; see README (extensions)
def menu_parse(out):
    """An extension's answer -> [(label, state, command)], or None when a line is not label<TAB>state<TAB>command
    확장의 답 -> [(이름, 상태, 명령)]. 한 줄이라도 이름<TAB>상태<TAB>명령이 아니면 None"""
    got = []
    for ln in out.splitlines():
        if not ln.strip():
            continue
        f = ln.split("\t")
        if len(f) != 3 or f[1] not in ("on", "off", "-"):
            return None
        # no escapes or control letters in a frame the sidebar draws itself / 사이드바가 그리는 화면에 이스케이프나 제어 글자는 넣지 않는다
        label = "".join(c for c in f[0] if c.isprintable()).strip()[:60]
        cmd = f[2].strip()
        if not label or not cmd or cmd in ("window:", "url:"):
            return None
        got.append((label, f[1], cmd))
    return got


def menu_items(d, wait=MENU_WAIT, lang=""):
    """[(label, state, command)] the installed extensions give for project folder d, all asked at once and given
    wait seconds in all; whatever goes wrong gives []
    설치된 확장들이 프로젝트 폴더 d 에 주는 [(이름, 상태, 명령)]. 한꺼번에 묻고 모두 합쳐 wait 초를 준다. 무엇이
    잘못되든 []"""
    here = os.path.dirname(os.path.realpath(__file__))
    try:
        found = subprocess.run([os.path.join(here, "hivemux"), "extensions"], capture_output=True, text=True,
                               timeout=wait, stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    env = dict(os.environ, HIVEMUX_BIN=here, HIVEMUX_LANG=lang or _env(here).get("HIVEMUX_LANG", ""))
    procs = []
    for ln in found.splitlines():
        path = ln.partition("\t")[2]
        if path:
            try:
                procs.append(subprocess.Popen([path, "menu", d], cwd=d, env=env, stdin=subprocess.DEVNULL,
                                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True))
            except OSError:
                pass
    # read them all side by side until each ends its answer or the time is up: one slow extension costs the others
    # nothing / 모두 나란히 읽는다. 저마다 답을 끝내거나 시간이 다 될 때까지: 느린 확장 하나가 다른 확장을 막지 않는다
    end = time.time() + wait
    outs = {p.stdout: [] for p in procs}
    reading = dict(outs)
    while reading and time.time() < end:
        for f in select.select(list(reading), [], [], max(0.0, end - time.time()))[0]:
            chunk = os.read(f.fileno(), 65536)
            if chunk:
                reading[f].append(chunk)
            else:
                del reading[f]
    got = []
    for p in procs:
        try:
            if p.stdout in reading:
                raise subprocess.TimeoutExpired(p.args, wait)
            p.wait(0.1)                 # its answer is all here; its exit code comes right after / 답은 다 왔다. 종료 코드는 곧 온다
        except subprocess.TimeoutExpired:
            # too slow: it and what it started go / 너무 느리다: 그것과 그것이 띄운 것을 끝낸다
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            try:
                p.wait(1)
            except subprocess.SubprocessError:
                pass
        finally:
            p.stdout.close()
        if p.returncode == 0:
            one = menu_parse(b"".join(outs[p.stdout]).decode(errors="replace")) or []
            if one:
                got += ([None] if got else []) + one       # a line between one extension's items and the next's / 확장마다 항목 사이에 선
    return got[:MENU_MAX]


def act(path, req, wait=ACT_WAIT):
    """A page's call to its extension: `<path> act` gets req as JSON on stdin and answers one JSON object; anything else
    (too big, slow, failing, not an object) is {"ok": false}  / 페이지가 확장을 부른다: `<path> act` 가 stdin 으로 req 를 받고
    JSON 객체 하나를 답한다. 그 밖은 (너무 크거나 느리거나 실패하거나 객체가 아님) {"ok": false}"""
    here = os.path.dirname(os.path.realpath(__file__))
    try:
        body = json.dumps(req)
        if not isinstance(req, dict) or len(body) > ACT_IN:
            return {"ok": False}
        r = subprocess.run([path, "act"], input=body, capture_output=True, text=True, timeout=wait,
                           env=_env(here), start_new_session=True)
        out = json.loads(r.stdout) if r.returncode == 0 and len(r.stdout) <= ACT_OUT else None
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        return {"ok": False}
    return out if isinstance(out, dict) else {"ok": False}


def offices(exts, wait=OFFICE_WAIT):
    """{name: cleaned answer or None} for [(name, path)], asked all together within `wait` seconds
    [(이름, 경로)] 에 대해 {이름: 다듬은 답 또는 None}. 모두 함께, `wait` 초 안에 묻는다"""
    here = os.path.dirname(os.path.realpath(__file__))
    env = _env(here)
    procs, got = [], {}
    for name, path in exts:
        try:
            procs.append((name, subprocess.Popen([path, "office"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                                 stdin=subprocess.DEVNULL, text=True, env=env, start_new_session=True)))
        except OSError:
            got[name] = None
    end = time.time() + wait
    for name, p in procs:
        try:
            out, _ = p.communicate(timeout=max(0.05, end - time.time()))
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            p.communicate()
            got[name] = None
            continue
        try:
            got[name] = clean_office(json.loads(out)) if p.returncode == 0 else None
        except ValueError:
            got[name] = None
    return got
