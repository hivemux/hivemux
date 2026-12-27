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
    """The state snapshot: None when the file is missing; a file that exists but cannot be read raises ValueError. Never read as "off":
    off is the explicit {"main": false} / 꺼짐은 {"main": false} 로 적힌 상태만"""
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


def is_on(c):
    return bool(c) and c.get("main") is not False


def paths_exempt(c):
    return [e for e in (c.get("exempt") or []) if e]


def changed(repo, c):
    """Paths a commit changes against its first parent: no rename detection, raw (unquoted) names / 바뀐 경로 (이름 바꾸기 추적 없음)"""
    p = subprocess.run(["git", "diff-tree", "-r", "--no-renames", "--name-only", "-z", "--root", "--no-commit-id", "-m", "--first-parent", c],
                       cwd=repo, capture_output=True)
    return [x for x in p.stdout.decode("utf-8", "surrogateescape").split("\0") if x] if p.returncode == 0 else []


def approved(team_dir):
    """Hashes with both a pass and a go, newest record first / 통과와 허락이 둘 다 있는 해시 (기록이 새로운 순)"""
    ps, gs = {}, {}
    for ts, k, h, _, _ in records(team_dir):
        d = ps if k == "pass" else gs if k == "go" else None
        if d is not None:
            d[h] = max(ts, d.get(h, 0))
    return sorted(ps.keys() & gs.keys(), key=lambda h: -max(ps[h], gs[h]))


def _commits(repo, hs):
    """The hashes that are commits here (one git call) / 이 저장소에 있는 커밋만"""
    if not hs:
        return []
    p = subprocess.run(["git", "cat-file", "--batch-check"], cwd=repo, input="\n".join(hs) + "\n", capture_output=True, text=True)
    return [h for h, l in zip(hs, p.stdout.splitlines()) if l.split()[1:2] == ["commit"]]


def _patch_id(repo, c):
    # --verbatim: whitespace counts, an indent-only change is not the approved patch / 공백도 다른 패치로 본다
    p = subprocess.run("git diff-tree -p --root -m --first-parent " + c + " | git patch-id --verbatim", shell=True, cwd=repo, capture_output=True, text=True)
    return p.stdout.split()[0] if p.returncode == 0 and p.stdout.split() else ""


def remote_tips(repo, base):
    """Tip of the remote-tracking copy of the base branch on the remote that branch tracks (branch.<base>.remote, else origin):
    what that remote already holds. Other remotes (a fork) are not trusted
    그 브랜치가 따르는 원격(없으면 origin)이 이미 가진 끝. 다른 원격(포크)은 믿지 않는다"""
    rc, name = _git(repo, "config", "--get", "branch.%s.remote" % base)
    name = name if rc == 0 and name and name != "." else "origin"
    rc, out = _git(repo, "for-each-ref", "--format=%(objectname)", "refs/remotes/%s/%s" % (name, base))
    return out.split() if rc == 0 else []


def missing(team_dir, repo, old, new, c):
    """[] when old->new is allowed, else the commits (short hash) without a pass+go. Only a fast-forward is judged by its new
    commits; any other move of the base (reset back, rewrite) needs the new tip itself approved
    old->new 를 허락하면 [], 아니면 통과/허락 없는 커밋들. 빨리감기가 아닌 이동은 새 끝 자체가 허락돼야 한다"""
    ok_commits = _commits(repo, approved(team_dir))
    tips = remote_tips(repo, c.get("base") or "")
    if old != ZERO and _git(repo, "merge-base", "--is-ancestor", old, new)[0] != 0:
        return [] if new in ok_commits else [new[:12] + " (not a fast-forward)"]
    args = ["rev-list", new] + (["^" + old] if old != ZERO else []) + ["^" + h for h in ok_commits + tips]
    rc, out = _git(repo, *args)
    todo = out.split() if rc == 0 else [new]
    bad, pe = [], paths_exempt(c)
    pids = None
    for x in todo:
        ch = changed(repo, x)
        if ch and pe and all(any(p == e or (e.endswith("/") and p.startswith(e)) for e in pe) for p in ch):
            continue
        if pids is None:                           # queue-rebuilt commits keep the patch of the one that passed (newest 50)
            pids = {_patch_id(repo, h) for h in ok_commits[:50]} - {""}
        if pids and _patch_id(repo, x) in pids:
            continue
        bad.append(x[:12])
    return bad


def _common(repo):
    rc, out = _git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return os.path.realpath(out) if rc == 0 and out else ""


def _ident(common):
    """(st_dev, st_ino) of the common dir: the same repository however its path is spelled / 같은 저장소인지 (장치, inode)"""
    try:
        s = os.stat(common)
        return [s.st_dev, s.st_ino]
    except OSError:
        return []


def _fold(common):
    """True when the file system ignores case (APFS): probed, never taken from config / 파일 시스템이 대소문자를 무시하는가 (설정 아님)"""
    return bool(common) and os.path.exists(os.path.join(common, "HEAD")) and os.path.exists(os.path.join(common, "head"))


def same_ref(ref, base, fold):
    want = "refs/heads/" + base
    return ref == want or (fold and ref.lower() == want.lower())


def _packed_has(common, ref, old, fold):
    """True when packed-refs holds ref at old: a delete of the loose copy is then a prune, not a removal / packed-refs 에 같은 값으로 있나"""
    try:
        with open(os.path.join(common, "packed-refs"), encoding="utf-8", errors="replace") as f:
            for l in f:
                p = l.split()
                if len(p) == 2 and p[0] == old and (p[1] == ref or (fold and p[1].lower() == ref.lower())):
                    return True
    except OSError:
        pass
    return False


def _base_tip(repo, base, fold):
    """What the base branch holds now (loose, packed or a case variant), "" if none / 지금 기본 브랜치가 가리키는 커밋"""
    rc, cur = _git(repo, "rev-parse", "--verify", "--quiet", "refs/heads/" + base)
    if rc == 0 and cur:
        return cur
    if fold:
        for l in _git(repo, "for-each-ref", "--format=%(objectname) %(refname)", "refs/heads")[1].splitlines():
            h, _, r = l.partition(" ")
            if same_ref(r, base, True):
                return h
    return ""


def check(team_dir, repo, base, lines, hint=False):
    """Hook side: the refused message, or "" to let it through. Judged from ref state and the state files only (never the caller's
    command line, tty or environment). A gate that is installed but has no readable state refuses the base branch
    훅: 막는 말. ref 상태와 상태 파일만 본다. 훅이 깔려 있는데 상태를 읽지 못하면 기본 브랜치를 막는다"""
    want = ("refs/heads/" + base).lower()
    cand = [p for p in (l.split() for l in lines) if len(p) == 3 and p[2].lower() == want]
    if not cand:
        return ""
    common = _common(repo)
    fold = _fold(common)
    cand = [p for p in cand if same_ref(p[2], base, fold)]
    if not cand or bypassed(team_dir):
        return ""
    try:
        c = config(team_dir)
    except ValueError as e:
        return f"main gate: {base} is refused, its state cannot be read ({e}); `hivemux team gate sync` (the person) fixes it"
    if c is None:
        return f"main gate: {base} is refused, the gate's state file is missing; `hivemux team gate sync` (the person) fixes it"
    if c.get("main") is False:                     # explicitly off
        return ""
    if not c.get("base") or not c.get("common"):
        return f"main gate: {base} is refused, the gate's state is incomplete; `hivemux team gate sync` (the person) fixes it"
    if (c["ident"] != _ident(common)) if c.get("ident") else c["common"] != common:    # a hook folder shared with another repository: not this team's repo
        return ""
    for old, new, ref in cand:
        if new == ZERO:
            if old != ZERO and _packed_has(common, ref, old, fold):    # pack-refs / gc prune of a loose copy that packed-refs holds
                continue
            return f"main gate: deleting {base} is refused"
        if old == ZERO:                            # an update without an old value: judge against what the branch holds now
            cur = _base_tip(repo, base, fold)
            if cur:
                old = cur
            elif not _git(repo, "for-each-ref", "--count=1", "refs/heads")[1]:
                continue                           # the repository's first branch
        if old == new:
            continue
        bad = missing(team_dir, repo, old, new, c)
        if bad:
            return (f"main gate: {base} cannot move to {new[:12]}: no qa pass + lead go for {', '.join(bad[:5])}"
                    f"{' ...' if len(bad) > 5 else ''}. qa: `hivemux team pass <hash> <result>`, lead: `hivemux team go <hash>`."
                    + (" If git already changed your files before this refusal, look at `git status`, then run `git reset --hard HEAD`."
                       if hint else ""))
    return ""


def unapproved(team_dir, repo):
    """Commits on the base branch since the gate went on that have no pass+go: whatever got past the hook / 관문을 켠 뒤 허락 없이 들어간 커밋"""
    c = config(team_dir)
    if not is_on(c) or not c.get("base"):
        return []
    tip = _base_tip(repo, c["base"], _fold(_common(repo)))
    since = c.get("since") or ""
    if not tip or tip == since:
        return []
    return missing(team_dir, repo, since or ZERO, tip, c) if since else []


def norm_base(b):
    """origin/main and refs/heads/main both mean the branch main / origin/main 도 main 브랜치"""
    b = (b or "").strip()
    for pre in ("refs/heads/", "origin/"):
        if b.startswith(pre):
            b = b[len(pre):]
    return b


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
    """The hook: a fixed PATH, stdin read by shell builtins, a shell pre-filter so other refs never start python, an empty transaction
    or an explicit off does nothing, and every other failure on the base branch is a refusal
    훅 본문: PATH 고정, 셸 내장으로 stdin 읽기, 빈 거래와 꺼짐은 아무 일도 안 함, 기본 브랜치가 아니면 파이썬을 안 띄움, 그 밖의 실패는 거부"""
    import shlex
    g, q = gdir(team_dir), shlex.quote
    pat = re.sub(r"([][\\.*^$])", r"\\\1", " refs/heads/" + base) + "$"
    return (f"#!/bin/sh\n{MARK}\nHM_PATH=$PATH; PATH=/usr/bin:/bin:/usr/sbin:/sbin\n"
            f"if [ \"$1\" != prepared ]; then PATH=$HM_PATH; if [ -x {q(chained)} ]; then exec {q(chained)} \"$@\"; fi; exit 0; fi\n"
            f"j=; [ -f {q(g + '/on.json')} ] && IFS= read -r j < {q(g + '/on.json')}\n"
            f"if [ \"$j\" = '{{\"main\": false}}' ]; then PATH=$HM_PATH; if [ -x {q(chained)} ]; then exec {q(chained)} \"$@\"; fi; exit 0; fi\n"
            f"in=; while IFS= read -r l || [ -n \"$l\" ]; do in=\"$in$l\n\"; done\n"
            f"if [ -n \"$in\" ] && printf '%s' \"$in\" | grep -i {q(pat)} >/dev/null; then\n"
            f"  PY={q(sys.executable)}; [ -x \"$PY\" ] || PY=$(command -v python3)\n"
            f"  if [ -n \"$PY\" ] && [ -f {q(g + '/on.json')} ] && [ -f {q(g + '/hivemux_gate.py')} ]; then\n"
            f"    printf '%s' \"$in\" | GIT_NO_REPLACE_OBJECTS=1 \"$PY\" -I {q(g + '/hivemux_gate.py')} check {q(team_dir)} {q(base)} || exit 1\n"
            f"  else\n    echo \"main gate: its state or code is missing in {g}: {base} is refused. The person runs: hivemux team gate sync\" >&2; exit 1\n  fi\nfi\n"
            f"PATH=$HM_PATH\nif [ -x {q(chained)} ]; then printf '%s' \"$in\" | {q(chained)} \"$@\" || exit $?; fi\nexit 0\n")


def active(team_dir, repo):
    """True when the hook git will run is ours and points at this team / git 이 부를 훅이 우리 것인가"""
    path = hook_path(repo)
    try:
        with open(path) as f:
            t = f.read()
    except OSError:
        return False
    return MARK in t and gdir(team_dir) in t and os.access(path, os.X_OK)


def hooks_problem(repo):
    """Why the hook cannot be put in place, "" when it can. A hooks folder shared with other repositories (global config, an
    absolute path outside this repo) judges them too; a relative one (husky) is not found from linked worktrees and would put a
    file into the tracked tree. Turning on is refused loudly / 훅을 깔 수 없는 까닭, 없으면 """""
    common = _common(repo)
    hp = hook_path(repo)
    if hp and common:
        real = os.path.realpath(os.path.dirname(hp))
        if real != common and not real.startswith(common + os.sep):
            return f"the hooks folder {real} is outside this repo's .git (a shared or symlinked folder): the gate would judge other repositories too. The gate stays off here; ask the lead"
    rc, out = _git(repo, "config", "--show-scope", "--get-all", "core.hooksPath")
    if rc != 0 or not out:
        return ""
    rc, top = _git(repo, "rev-parse", "--show-toplevel")
    top = os.path.realpath(top) if rc == 0 else ""
    for line in out.splitlines():
        scope, _, val = line.partition("\t")
        v = os.path.expanduser(val.strip())
        if scope not in ("local", "worktree"):
            return f"core.hooksPath is set in {scope} config ({val}): that folder is shared with other repositories. The gate stays off here: ask the lead"
        if not os.path.isabs(v):
            return (f"core.hooksPath is the relative path {val} (husky): linked worktrees would not find the hook and it would be added to the tracked tree. "
                    f"The gate stays off here (husky is not supported yet): ask the lead")
        real = os.path.realpath(v)
        if common and (real == common or real.startswith(common + os.sep)):
            continue
        if top and (real == top or real.startswith(top + os.sep)) and not _git(repo, "ls-files", "--", real)[1]:
            continue
        return f"core.hooksPath {val} is outside this repo or holds tracked files: the hook would be shared or committed. The gate stays off here: ask the lead"
    return ""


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


def sync(team_dir, repo, cfg, ack=False):
    """[gate] main on: state snapshot (base, repo, the tip it started from), a copy of this code beside it, the hook; off: the state
    becomes an explicit {"main": false} (a missing state refuses the base). True when on and active. Raises ValueError with the
    reason when the hook cannot be put in place. Only the person runs this (hivemux-team checks the role)
    켜기: 상태, 코드 사본, 훅. 끄기: {"main": false} 를 적는다. 훅을 못 깔면 ValueError"""
    f = os.path.join(gdir(team_dir), "on.json")
    if cfg and cfg.get("main"):
        why = hooks_problem(repo)
        if why:
            raise ValueError(why)
        base = norm_base(cfg.get("base")) or default_base(repo)
        common = _common(repo)
        try:
            prev = config(team_dir) or {}
        except ValueError:
            prev = {}
        since = prev.get("since") if (not ack and prev.get("base") == base and prev.get("common") == common) else ""
        if not since:
            since = _base_tip(repo, base, _fold(common))
        os.makedirs(gdir(team_dir), exist_ok=True)
        shutil.copyfile(os.path.realpath(__file__), os.path.join(gdir(team_dir), "hivemux_gate.py"))
        if not install(team_dir, repo, base):
            return False
        with open(f, "w") as fh:
            json.dump({"main": True, "base": base, "common": common, "ident": _ident(common), "since": since, "exempt": cfg.get("exempt", EXEMPT_DEFAULT)}, fh)
        return active(team_dir, repo)
    if active(team_dir, repo):                     # our hook is in place: it must find an explicit off, not a missing file
        os.makedirs(gdir(team_dir), exist_ok=True)
        with open(f, "w") as fh:
            json.dump({"main": False}, fh)
    else:
        try:
            os.remove(f)
        except OSError:
            pass
    return False


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "check":
        msg = check(sys.argv[2], os.getcwd(), sys.argv[3], sys.stdin.read().splitlines(), hint=True)   # hook path only: the tree may have moved
        if msg:
            print(msg, file=sys.stderr)
            sys.exit(1)
