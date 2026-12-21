"""What a deploy record learns from git: the head of a lane's branch, and what a release holds (first-parent range).
No project or service is named; a folder that is not a git repo answers nothing. / 배포 기록이 git 에서 아는 것: 레인 브랜치 끝, 릴리스에 든 것"""
import re, subprocess

TRAILER = re.compile(r"^(co-authored-by|claude-session|signed-off-by)\s*:", re.I)


def git(folder, *a, t=20):
    try:
        r = subprocess.run(["git", "-C", folder, *a], capture_output=True, text=True, timeout=t, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return 1, ""
    return r.returncode, r.stdout.strip()


def commit_of(folder, ref):
    """Full sha of a ref/sha, or "" """
    if not ref:
        return ""
    rc, out = git(folder, "rev-parse", "--verify", "-q", ref + "^{commit}")
    return out if rc == 0 else ""


def branch_head(folder, hints=()):
    """sha of the first hint that resolves, else the remote default branch, main, master; "" when none / 힌트, 원격 기본, main, master 순"""
    cands = [h for h in hints if h]
    rc, ref = git(folder, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
    if rc == 0 and ref:
        cands.append(ref.split("/", 1)[1] if "/" in ref else ref)
    cands += ["main", "master"]
    for c in cands:
        sha = commit_of(folder, c)
        if sha:
            return sha
    return ""


def contents(folder, prev, this, limit=200):
    """The pieces between two commits: first-parent log, one entry per commit: {sha, text (title), by}. Without a start: none
    두 커밋 사이: first-parent 로그, 커밋마다 하나. 시작이 없으면 없음"""
    this = commit_of(folder, this)
    if not this or not commit_of(folder, prev):
        return []
    rc, out = git(folder, "rev-list", "--first-parent", "--reverse", "--format=%H%x1f%an%x1f%s", f"{commit_of(folder, prev)}..{this}", t=30)
    if rc:
        return []
    items = []
    for ln in out.splitlines():
        if "\x1f" not in ln:
            continue
        sha, by, subj = ln.split("\x1f", 2)
        items.append({"sha": sha[:10], "text": subj.strip()[:160], "by": by})
    return items[-limit:]
