"""HQ Keeper settings (plan-hq-keeper-settings): the paid Remote add-on does the work, this only runs `hivemux remote ... --json`.
Every call to it is in `_call`; nothing is kept here and no keychain is read in this process (the add-on's running connector does).
If the add-on changes its wire, only this file changes. Never reachable from a phone: no action here is in the seam's allow-list."""
import json
import os
import re
import subprocess

import hivemux_phone

HERE = os.path.dirname(os.path.realpath(__file__))
_ID = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9_.:-]{0,63}$")      # a pair id / device id goes into argv after `--` (so a leading - or _ is fine); no spaces
_INVITE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{3,63}$")
PAIR_STATES = {"waiting": "waiting", "claimed": "sas", "approved": "done", "denied": "denied", "expired": "expired",
               "cancelled": "denied", "refused": "failed"}          # the add-on's names -> the page's (hq-keeper-seam-proposal §3)
_SAS = re.compile(r"^[0-9A-Za-z ]{1,12}$")
ACTIONS = ("keeper/on", "keeper/off", "keeper/pair-start", "keeper/pair-poll", "keeper/pair-approve", "keeper/pair-deny",
           "keeper/pair-cancel", "keeper/revoke")


def _call(args, timeout=15, ids=()):
    """(ok, the JSON object or None, the message to show, the code). The add-on answers one JSON object: {"ok":true,...} or
    {"ok":false,"code","msg"}; exit 69 = its connector is not running. Never raises, never waits past `timeout`.
    `ids` go last after a bare `--` (the add-on reads everything after it as plain arguments, so an id may start with -)"""
    try:
        r = subprocess.run([os.path.join(HERE, "hivemux"), "remote", *args, "--json", *(["--", *ids] if ids else [])], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, None, "no answer", "no-answer"
    except (OSError, subprocess.SubprocessError):
        return False, None, "failed", "failed"
    try:
        d = json.loads(r.stdout)
    except ValueError:
        d = None
    d = d if isinstance(d, dict) else None
    code = "connector-not-running" if r.returncode == 69 else _s(d.get("code"), 40) if d else ""
    msg = _s(d.get("msg"), 300) if d else ""
    ok = r.returncode == 0 and d is not None and d.get("ok") is True
    return ok, d, msg or ("" if ok else (r.stderr or r.stdout).strip()[:300]), code


def installed():
    """Is the add-on there: the dispatcher's own list of extensions"""
    try:
        r = subprocess.run([os.path.join(HERE, "hivemux"), "extensions"], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and any(ln.split("\t")[0] == "remote-team" for ln in r.stdout.splitlines())


def _s(v, n=80):
    return str(v if v is not None else "")[:n]


def _plan(d):
    p = d.get("plan") if isinstance(d, dict) else None
    if not isinstance(p, dict):
        return None
    days = p.get("daysLeft")
    return {"kind": _s(p.get("kind"), 20), "daysLeft": days if isinstance(days, int) and not isinstance(days, bool) else None}


def state(folders):
    """What the Keeper place shows. {"installed": False} when the add-on is missing; the add-on's own answer otherwise"""
    if not installed():
        return {"ok": True, "installed": False}
    ok, d, msg, code = _call(["status"], timeout=3)
    if not ok:
        return {"ok": True, "installed": True, "on": False, "unknown": True, "say": msg, "code": code}
    out = {"ok": True, "installed": True, "on": bool(d.get("on")), "running": bool(d.get("running")), "relay": _s(d.get("relay"), 40),
           "paired": d.get("paired") if isinstance(d.get("paired"), int) else 0, "plan": _plan(d), "why": _s(d.get("why"), 120)}
    if out["on"]:
        ok, dv, _, _ = _call(["devices"], timeout=5)
        devs = dv.get("devices") if ok else None
        out["devices"] = [{"id": _s(x.get("id"), 64), "label": _s(x.get("label")), "paired": _s(x.get("paired"), 40)}
                          for x in (devs if isinstance(devs, list) else []) if isinstance(x, dict) and _ID.match(_s(x.get("id"), 64))]
        got = hivemux_phone.enabled()
        out["projects"] = [{"name": n, "on": n in (got or [])} for n in sorted(folders)] if got is not None else []
    return out


def _fail(msg, code="", **kw):
    return {"ok": False, "say": msg or "failed", "code": code, **kw}


def _qr(q):
    """The code as rows of 0/1 the page draws itself (nothing injectable), or ""."""
    rows = q.get("rows") if isinstance(q, dict) else None
    if not isinstance(rows, list) or not 0 < len(rows) <= 177 or not all(isinstance(r, str) and re.fullmatch(r"[01]{1,177}", r) for r in rows):
        return ""
    return rows


def act(action, req):
    """One Keeper action, as the HQ page sends it. {"ok", "say", "code", ...}"""
    if action not in ACTIONS:
        return _fail("No such action", "bad-action")
    if not installed():
        return _fail("Remote is not installed", "not-installed", none=True)
    pid = str(req.get("pairId", ""))
    if action in ("keeper/on", "keeper/off"):
        ok, d, msg, code = _call([action[7:]])
        return {"ok": True, "say": ""} if ok else _fail(msg, code)
    if action == "keeper/pair-start":
        args = ["pair", "start"]
        inv = str(req.get("invite") or "")
        if inv:
            if not _INVITE.match(inv):
                return _fail("Invalid invite code", "invite-invalid")
            args += ["--invite", inv]
        ok, d, msg, code = _call(args)
        if not ok or not _ID.match(_s(d.get("pairId"), 64)):
            return _fail(msg, code)
        return {"ok": True, "say": "", "pairId": d["pairId"], "link": _s(d.get("link"), 300), "qr": _qr(d.get("qr"))}
    if action == "keeper/revoke":
        dev = str(req.get("device", ""))                # the device id the list gave
        if not _ID.match(dev):
            return _fail("No such device", "no-device")
        ok, d, msg, code = _call(["revoke"], ids=[dev])
        return {"ok": True, "say": ""} if ok else _fail(msg, code)
    if not _ID.match(pid):
        return _fail("No such pairing", "no-pairing")
    if action == "keeper/pair-poll":
        ok, d, msg, code = _call(["pair", "poll"], ids=[pid])
        if not ok:
            return _fail(msg, code)
        return {"ok": True, "say": "", "state": PAIR_STATES.get(d.get("state"), "waiting"), "sas": _s(d.get("sas"), 12)}
    args = ["pair", action[12:]]
    if action == "keeper/pair-approve":                 # the digits the person just compared go back: no blind approve
        sas = str(req.get("sas", ""))
        if not _SAS.match(sas):
            return _fail("No digits to confirm", "no-digits")
        args += ["--sas", sas]
    ok, d, msg, code = _call(args, ids=[pid])
    return {"ok": True, "say": "", "device": _s((d or {}).get("devId"), 64)} if ok else _fail(msg, code)
