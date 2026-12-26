"""Main gate: the base branch moves only for commits that qa passed and the lead okayed. A git reference-transaction hook
refuses the update itself, so no command, tool or role can skip it by wording. Nothing here names a project: the branch and the
exempt paths come from team.toml [gate] (snapshot in <team dir>/gate/on.json), records live per team folder.
메인 관문: 기본 브랜치는 qa 가 통과시키고 리드가 허락한 커밋으로만 움직인다. git reference-transaction 훅이 갱신 자체를 막는다.
Records: <team dir>/gate/records.tsv  ts, kind (pass|go|bypass), hash, by, text
"""
import json, os, re, shutil, subprocess, sys, time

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
    """The snapshot of [gate] (None = off). A file that exists but cannot be read raises ValueError: a gate that is on fails loud, never silently off"""
    f = os.path.join(gdir(team_dir), "on.json")
    if not os.path.exists(f):
        return None
    try:
        with open(f) as fh:
            c = json.load(fh)
    except (OSError, ValueError) as e:
        raise ValueError(f"{f}: {e}")
    if not isinstance(c, dict):
        raise ValueError(f"{f}: not an object")
    return c


def paths_exempt(c):
    return [e for e in (c.get("exempt") or []) if e]


def changed(repo, c):
    """Paths a commit changes against its first parent: no rename detection, raw (unquoted) names / 바뀐 경로 (이름 바꾸기 추적 없음)"""
    p = subprocess.run(["git", "diff-tree", "-r", "--no-renames", "--name-only", "-z", "--root", "--no-commit-id", "-m", "--first-parent", c],
                       cwd=repo, capture_output=True)
    return [x for x in p.stdout.decode("utf-8", "surrogateescape").split("\0") if x] if p.returncode == 0 else []


def approved(team_dir):
    """Hashes with both a pass and a go / 통과와 허락이 둘 다 있는 해시"""
    r = records(team_dir)
    return {h for _, k, h, _, _ in r if k == "pass"} & {h for _, k, h, _, _ in r if k == "go"}


def _patch_id(repo, c):
    p = subprocess.run("git diff-tree -p --root -m --first-parent " + c + " | git patch-id --stable", shell=True, cwd=repo, capture_output=True, text=True)
    return p.stdout.split()[0] if p.returncode == 0 and p.stdout.split() else ""


def missing(team_dir, repo, old, new, c):
    """[] when old->new is allowed, else the commits (short hash) without a pass+go. Only a fast-forward is judged by its new
    commits; any other move of the base (reset back, rewrite) needs the new tip itself approved
    old->new 를 허락하면 [], 아니면 통과/허락 없는 커밋들. 빨리감기가 아닌 이동은 새 끝 자체가 허락돼야 한다"""
    ok = approved(team_dir)
    ok_commits = [h for h in ok if full_hash(repo, h)]
    if old != ZERO and _git(repo, "merge-base", "--is-ancestor", old, new)[0] != 0:
        return [] if new in ok_commits else [new[:12] + " (not a fast-forward)"]
    args = ["rev-list", new] + (["^" + old] if old != ZERO else []) + ["^" + h for h in ok_commits]
    rc, out = _git(repo, *args)
    todo = out.split() if rc == 0 else [new]
    bad, pe = [], paths_exempt(c)
    pids = None
    for x in todo:
        ch = changed(repo, x)
        if ch and pe and all(any(p == e or (e.endswith("/") and p.startswith(e)) for e in pe) for p in ch):
            continue
        if pids is None:                           # queue-rebuilt commits keep the patch of the one that passed
            pids = {_patch_id(repo, h) for h in sorted(ok_commits)[-50:]} - {""}
        if pids and _patch_id(repo, x) in pids:
            continue
        bad.append(x[:12])
    return bad


def same_ref(ref, base, repo):
    """refs/heads/<base>, ignoring case when the repo's file system does (APFS) / 대소문자 구분 없는 파일 시스템이면 대소문자 무시"""
    want = "refs/heads/" + base
    if ref == want:
        return True
    return _git(repo, "config", "--type=bool", "core.ignorecase")[1] == "true" and ref.lower() == want.lower()


def _packing():
    """True when the git process that runs the hook is `git pack-refs` (its prune is not a deletion) / 훅을 부른 git 이 pack-refs 인가"""
    try:
        pp = os.environ.get("HM_GATE_PPID", "")
        out = subprocess.run(["ps", "-o", "args=", "-p", pp], capture_output=True, text=True, errors="replace").stdout if pp.isdigit() else ""
    except OSError:
        return False
    return bool(re.search(r"(^|/)git\S* (-\S+ \S+ )*(-\S+ )*pack-refs\b", out.strip()))


def check(team_dir, repo, base, lines):
    """Hook side: the refused message, or "" to let it through. base is fixed in the hook text; on.json holds the rest / 훅: 막는 말"""
    try:
        c = config(team_dir)
    except ValueError as e:
        c = {"unreadable": str(e)}
    if c is None or bypassed(team_dir):
        return ""
    for l in lines:
        p = l.split()
        if len(p) != 3 or not same_ref(p[2], base, repo):
            continue
        old, new, ref = p
        if "unreadable" in c:
            return f"main gate: {base} is refused, its config cannot be read ({c['unreadable']}); fix it or `hivemux team gate sync`"
        if new == ZERO and _packing():                  # pack-refs / gc prune loose refs that are already in packed-refs
            continue
        if new == ZERO:
            return f"main gate: deleting {base} is refused"
        if old == ZERO:                            # an update without an old value: judge against what the ref holds now
            rc, cur = _git(repo, "rev-parse", "--verify", "--quiet", ref)
            if rc != 0:
                continue                           # the branch does not exist yet: its first commit
            old = cur
        if old == new:
            continue
        bad = missing(team_dir, repo, old, new, c)
        if bad:
            return (f"main gate: {base} cannot move to {new[:12]}: no qa pass + lead go for {', '.join(bad[:5])}"
                    f"{' ...' if len(bad) > 5 else ''}. qa: `hivemux team pass <hash> <result>`, lead: `hivemux team go <hash>`.")
    return ""


def default_base(repo):
    """The base branch: origin/HEAD, else main or master if there, else main / 기본 브랜치"""
    rc, out = _git(repo, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    if rc == 0 and "/" in out:
        return out.split("/", 1)[1]
    for b in ("main", "master"):
        if _git(repo, "rev-parse", "--verify", "--quiet", "refs/heads/" + b)[0] == 0:
            return b
    return "main"


def hook_path(repo):
    """The reference-transaction hook git will run (honours core.hooksPath) / git 이 실제로 부르는 훅 자리"""
    rc, out = _git(repo, "rev-parse", "--path-format=absolute", "--git-path", "hooks/reference-transaction")
    return out if rc == 0 else ""


def hook_text(team_dir, chained, base):
    import shlex
    g, q = gdir(team_dir), shlex.quote
    return (f"#!/bin/sh\n{MARK}\nin=$(cat)\n"
            f"if [ \"$1\" = prepared ] && [ -f {q(g + '/on.json')} ]; then\n"
            f"  PY={q(sys.executable)}; [ -x \"$PY\" ] || PY=$(command -v python3)\n"
            f"  if [ -n \"$PY\" ] && [ -f {q(g + '/hivemux_gate.py')} ]; then\n"
            f"    printf '%s\\n' \"$in\" | HM_GATE_PPID=$PPID \"$PY\" {q(g + '/hivemux_gate.py')} check {q(team_dir)} {q(base)} || exit 1\n"
            f"  elif printf '%s\\n' \"$in\" | grep -qi {q(' refs/heads/' + base + '$')}; then\n"
            f"    echo \"main gate: its code is missing in {g}: {base} is refused. Run: hivemux team gate sync\" >&2; exit 1\n  fi\nfi\n"
            f"if [ -x {q(chained)} ]; then printf '%s\\n' \"$in\" | {q(chained)} \"$@\" || exit $?; fi\nexit 0\n")


def active(team_dir, repo):
    """True when the hook git will run is ours and points at this team / git 이 부를 훅이 우리 것인가"""
    path = hook_path(repo)
    try:
        with open(path) as f:
            t = f.read()
    except OSError:
        return False
    return MARK in t and gdir(team_dir) in t and os.access(path, os.X_OK)


def install(team_dir, repo, base):
    """Put the hook where git looks for it (core.hooksPath too), keeping a hook already there as the chained one / 훅을 넣는다. 있던 훅은 이어서 부른다"""
    path = hook_path(repo)
    if not path:
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    chained = path + ".chained"
    try:
        with open(path) as f:
            old = f.read()
    except OSError:
        old = ""
    if old and MARK not in old:
        os.replace(path, chained)
    with open(path, "w") as f:
        f.write(hook_text(team_dir, chained, base))
    os.chmod(path, 0o755)
    return True


def sync(team_dir, repo, cfg):
    """[gate] main on: snapshot, a copy of this code beside it, the hook; off: remove the snapshot (the hook then passes all). True when on and active"""
    f = os.path.join(gdir(team_dir), "on.json")
    if cfg and cfg.get("main"):
        base = cfg.get("base") or default_base(repo)
        os.makedirs(gdir(team_dir), exist_ok=True)
        shutil.copyfile(os.path.realpath(__file__), os.path.join(gdir(team_dir), "hivemux_gate.py"))
        with open(f, "w") as fh:
            json.dump({"base": base, "exempt": cfg.get("exempt", EXEMPT_DEFAULT)}, fh)
        return install(team_dir, repo, base) and active(team_dir, repo)
    try:
        os.remove(f)
    except OSError:
        pass
    return False


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "check":
        msg = check(sys.argv[2], os.getcwd(), sys.argv[3], sys.stdin.read().splitlines())
        if msg:
            print(msg, file=sys.stderr)
            sys.exit(1)
