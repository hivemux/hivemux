"""A project's identity is its repository, not its folder (a renamed or moved folder is the same project).

repo_id(folder) -> (id, git common dir): the id of the origin remote, else the value of `git config --local hivemux.id`
(an extension writes it when it connects a project with no remote; opaque, never parsed here). "" when there is none.
The form of a remote's id: host__owner__repo, host lowercase, scheme, user@, port, trailing / and .git stripped, ssh
host:path equal to https host/path, every character outside [A-Za-z0-9.-] -> "_" (group/sub -> group_sub).
Compare ids case-insensitively. The common dir tells a repository's worktrees (one project) from a copy (two)."""
import os, re, subprocess, time

TTL = 60
_cache = {}


def _clean(s):
    return re.sub(r"[^A-Za-z0-9.-]", "_", s)


def remote_id(url):
    u = url.strip()
    m = re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://(.*)$", u)
    if m:
        auth, _, path = m.group(1).partition("/")
        host = auth.rsplit("@", 1)[-1].rsplit(":", 1)[0]
    else:
        m = re.match(r"^(?:[^@/:]+@)?([^:/]+):(.+)$", u)         # scp form: [user@]host:path
        if not m:
            return ""
        host, path = m.group(1), m.group(2)
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    parts = [p for p in path.split("/") if p]
    if not host or len(parts) < 2:
        return ""
    return "__".join([_clean(host.lower()), _clean("/".join(parts[:-1])), _clean(parts[-1])])


def repo_id(folder):
    """(id, common dir) of the repository the folder is in; ("", "") when it is no git folder or names no identity"""
    key = os.path.realpath(folder)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    out = ("", "")
    try:
        common = subprocess.run(["git", "-C", key, "rev-parse", "--git-common-dir"], capture_output=True, text=True,
                                timeout=10, stdin=subprocess.DEVNULL)
        if common.returncode == 0 and common.stdout.strip():
            cd = os.path.realpath(os.path.join(key, common.stdout.strip()))
            cfg = subprocess.run(["git", "-C", key, "config", "--local", "--get-regexp", r"^(remote\.origin\.url|hivemux\.id)$"],
                                 capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL).stdout
            vals = dict(l.split(" ", 1) for l in cfg.splitlines() if " " in l)
            rid = remote_id(vals.get("remote.origin.url", "")) or vals.get("hivemux.id", "").strip()
            out = (rid, cd) if rid else ("", "")
    except (OSError, subprocess.SubprocessError):
        pass
    _cache[key] = (time.time(), out)
    return out


def unique_ids(folders):
    """{folder: id lowercase} of the folders whose repository identity is clear: no id, or the same id in two different
    repositories (a copy), gives no entry"""
    got = {f: repo_id(f) for f in folders}
    commons = {}
    for rid, cd in got.values():
        if rid:
            commons.setdefault(rid.lower(), set()).add(cd)
    return {f: rid.lower() for f, (rid, cd) in got.items() if rid and len(commons[rid.lower()]) == 1}
