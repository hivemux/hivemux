"""Main gate: the base branch moves only for commits that qa passed and the lead okayed. A git reference-transaction hook
refuses the update itself, so no command, tool or role can skip it by wording. Nothing here names a project: the branch and the
exempt paths come from team.toml [gate] (snapshot in <team dir>/gate/on.json), records live per team folder.
메인 관문: 기본 브랜치는 qa 가 통과시키고 리드가 허락한 커밋으로만 움직인다. git reference-transaction 훅이 갱신 자체를 막는다.
Records: <team dir>/gate/records.tsv  ts, kind (pass|go|bypass), hash, by, text
"""
import json, os, re, subprocess, sys, time

BYPASS_SECS = 600
ZERO = "0" * 40
EXEMPT_DEFAULT = ["README.ko.md", "CHANGELOG.md", "docs/"]
MARK = "# hivemux main gate"


def gdir(team_dir):
    return os.path.join(team_dir, "gate")


def _git(cwd, *a):
    p = subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True)
    return p.returncode, p.stdout.strip()


def records(team_dir):
    out = []
    try:
        with open(os.path.join(gdir(team_dir), "records.tsv"), encoding="utf-8") as f:
            for l in f:
                p = l.rstrip("\n").split("\t", 4)
                if len(p) >= 4 and p[0].isdigit():
                    out.append((int(p[0]), p[1], p[2], p[3], p[4] if len(p) > 4 else ""))
    except OSError:
        pass
    return out


def add_record(team_dir, kind, h, by, text=""):
    os.makedirs(gdir(team_dir), exist_ok=True)
    with open(os.path.join(gdir(team_dir), "records.tsv"), "a", encoding="utf-8") as f:
        f.write(f"{int(time.time())}\t{kind}\t{h}\t{by}\t{' '.join(text.split())}\n")


def full_hash(repo, h):
    rc, out = _git(repo, "rev-parse", "--verify", "--quiet", h + "^{commit}")
    return out if rc == 0 else ""


def bypassed(team_dir, now=None):
    try:
        with open(os.path.join(gdir(team_dir), "bypass.json")) as f:
            return (now or time.time()) < float(json.load(f).get("until", 0))
    except (OSError, ValueError, TypeError):
        return False


def lift(team_dir, by, reason):
    now = int(time.time())
    os.makedirs(gdir(team_dir), exist_ok=True)
    with open(os.path.join(gdir(team_dir), "bypass.json"), "w") as f:
        json.dump({"until": now + BYPASS_SECS, "by": by, "reason": reason, "at": now}, f)
    add_record(team_dir, "bypass", "-", by, reason)


def config(team_dir):
    try:
        with open(os.path.join(gdir(team_dir), "on.json")) as f:
            c = json.load(f)
        return c if isinstance(c, dict) and c.get("base") else None
    except (OSError, ValueError):
        return None


def paths_exempt(c):
    return [e for e in (c.get("exempt") or []) if e]


def changed(repo, c):
    rc, out = _git(repo, "diff", "--name-only", c + "^1", c)
    if rc != 0:                                    # root commit
        rc, out = _git(repo, "diff-tree", "--root", "--no-commit-id", "--name-only", "-r", c)
    return out.splitlines() if rc == 0 else []


def approved(team_dir):
    """Hashes with both a pass and a go / 통과와 허락이 둘 다 있는 해시"""
    r = records(team_dir)
    return {h for _, k, h, _, _ in r if k == "pass"} & {h for _, k, h, _, _ in r if k == "go"}


def missing(team_dir, repo, old, new, c):
    """[] when the update old->new is allowed, else the commits (short hash) that lack a pass+go / 막힌 커밋들"""
    ok = approved(team_dir)
    bad = []
    rc, out = _git(repo, "rev-list", (old + ".." if old != ZERO else "") + new)
    for x in out.split() if rc == 0 else [new]:
        if any(_git(repo, "merge-base", "--is-ancestor", x, h)[0] == 0 for h in ok):
            continue
        ch = changed(repo, x)
        pe = paths_exempt(c)
        if ch and pe and all(any(p == e or (e.endswith("/") and p.startswith(e)) for e in pe) for p in ch):
            continue
        bad.append(x[:12])
    return bad


def check(team_dir, repo, lines):
    """Hook side: the refused message, or "" to let it through / 훅: 막는 말, 통과면 빈 문자열"""
    c = config(team_dir)
    if not c or bypassed(team_dir):
        return ""
    for l in lines:
        p = l.split()
        if len(p) != 3 or p[2] != "refs/heads/" + c["base"]:
            continue
        old, new = p[0], p[1]
        if new == ZERO:
            return f"main gate: deleting {c['base']} is refused"
        bad = missing(team_dir, repo, old, new, c)
        if bad:
            return (f"main gate: {c['base']} cannot move to {new[:12]}: no qa pass + lead go for {', '.join(bad[:5])}"
                    f"{' ...' if len(bad) > 5 else ''}. qa: `hivemux team pass <hash> <result>`, lead: `hivemux team go <hash>`.")
    return ""


def hook_text(team_dir, chained):
    me = os.path.realpath(__file__)
    return (f"#!/bin/sh\n{MARK}\nin=$(cat)\n"
            f"if [ \"$1\" = prepared ] && [ -f '{gdir(team_dir)}/on.json' ]; then\n"
            f"  printf '%s\\n' \"$in\" | '{sys.executable}' '{me}' check '{team_dir}' || exit 1\nfi\n"
            f"if [ -x '{chained}' ]; then printf '%s\\n' \"$in\" | '{chained}' \"$@\" || exit $?; fi\nexit 0\n")


def install(team_dir, repo):
    """Put the hook in the repo, keeping any hook already there as the chained one / 훅을 넣는다. 있던 훅은 이어서 부른다"""
    rc, common = _git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if rc != 0:
        return False
    hd = os.path.join(common, "hooks")
    os.makedirs(hd, exist_ok=True)
    path, chained = os.path.join(hd, "reference-transaction"), os.path.join(hd, "reference-transaction.chained")
    try:
        with open(path) as f:
            old = f.read()
    except OSError:
        old = ""
    if old and MARK not in old:
        os.replace(path, chained)
    with open(path, "w") as f:
        f.write(hook_text(team_dir, chained))
    os.chmod(path, 0o755)
    return True


def sync(team_dir, repo, cfg):
    """[gate] main on: write the snapshot and install the hook; off: remove the snapshot (the hook then passes everything)"""
    f = os.path.join(gdir(team_dir), "on.json")
    if cfg and cfg.get("main"):
        os.makedirs(gdir(team_dir), exist_ok=True)
        with open(f, "w") as fh:
            json.dump({"base": cfg.get("base") or "main", "exempt": cfg.get("exempt", EXEMPT_DEFAULT)}, fh)
        return install(team_dir, repo)
    try:
        os.remove(f)
    except OSError:
        pass
    return False


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "check":
        msg = check(sys.argv[2], os.getcwd(), sys.stdin.read().splitlines())
        if msg:
            print(msg, file=sys.stderr)
            sys.exit(1)
