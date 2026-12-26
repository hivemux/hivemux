"""Which projects show on the phone: the paid Remote add-on owns the list; this only runs its command (docs/remote-seam.md §5).
No copy is kept here: every read is `hivemux remote project list`, the name always explicit."""
import os
import subprocess

HERE = os.path.dirname(os.path.realpath(__file__))


def _run(*args):
    try:
        r = subprocess.run([os.path.join(HERE, "hivemux"), "remote", "project", *args], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    return r


def enabled():
    """The names on the phone, or None when the add-on is not installed or does not answer (no toggle then)"""
    r = _run("list")
    if r is None or r.returncode != 0:
        return None
    return [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]


def state(project):
    """{"ok": True, "on": bool} or {"ok": False, "none": True}"""
    got = enabled()
    return {"ok": False, "none": True} if got is None else {"ok": True, "on": project in got}


def set_on(project, on):
    """Run `project on|off <name>`; the result is read back from `list`. {"ok", "say", "on"}"""
    if enabled() is None:
        return {"ok": False, "say": "Remote is not installed", "none": True}
    r = _run("on" if on else "off", project)
    if r is None or r.returncode != 0:
        say = ((r.stderr or r.stdout).strip() if r else "") or "failed"
        return {"ok": False, "say": say, "on": state(project).get("on", False)}
    got = state(project)
    return {"ok": True, "say": "", "on": got.get("on", False)}
