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


def is_ancestor(folder, a, b):
    """True when commit a is b or lies behind it / a 가 b 이거나 b 의 조상이면 참"""
    a, b = commit_of(folder, a), commit_of(folder, b)
    return bool(a and b) and git(folder, "merge-base", "--is-ancestor", a, b)[0] == 0


def _title(subj, body, side=""):
    """A merge commit's plain title: the first body line that is no trailer (GitHub puts the PR title there), the PR number as a suffix
    머지 커밋의 제목: 본문의 첫 줄 (트레일러 아님), PR 번호는 뒤에 붙인다"""
    line = next((x.strip() for x in body.splitlines() if x.strip() and not x.strip().startswith("#") and not TRAILER.match(x.strip())), "")
    m = re.match(r"Merge pull request #(\d+)", subj)
    if not line:
        return side if side and subj.startswith("Merge ") and not side.startswith("Merge ") else subj      # no body: the merged branch's own last subject / 본문이 없으면 합친 가지의 제목
    return f"{line} (#{m.group(1)})" if m and f"#{m.group(1)}" not in line else line


BACK_MERGE = re.compile(r"^Merge (?:remote-tracking )?branch '([^']+)'(?: of \S+)? into ")


def _base_names(folder):
    names = {"main", "master"}
    rc, ref = git(folder, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
    if rc == 0 and ref:
        names.add(ref.split("/", 1)[1] if "/" in ref else ref)
    return names


def contents(folder, prev, this, limit=200):
    """The pieces between two commits: first-parent log, one entry per commit: {sha, text (title), by}. A merge commit is titled by its
    body and owned by the author of the merged branch; a back-merge of the base branch is replaced by the commits it brought in.
    Git work: one log, one lookup for all merged branches (after the limit), one list per back-merge. Without a start: none
    두 커밋 사이: first-parent 로그, 커밋마다 하나. 머지 커밋은 본문으로 제목, 합친 가지의 작성자가 주인. 기반 가지를 되가져온 머지는 그 커밋들로. 시작이 없으면 없음"""
    this = commit_of(folder, this)
    prev = commit_of(folder, prev)
    if not this or not prev:
        return []
    rc, out = git(folder, "log", "--first-parent", "--reverse", "--format=%H%x01%P%x01%an%x01%s%x01%b%x02", f"{prev}..{this}", t=30)
    if rc:
        return []
    recs = []
    for rec in out.split("\x02"):
        p = rec.strip("\n").split("\x01", 4)
        if len(p) == 5:
            recs.append(p)
    recs = recs[-limit:]
    seconds = list(dict.fromkeys(r[1].split()[1] for r in recs if len(r[1].split()) >= 2))
    side = {}
    if seconds:
        rc2, o2 = git(folder, "log", "--no-walk=unsorted", "--format=%H%x01%an%x01%s", *seconds, t=30)
        for line in o2.splitlines() if rc2 == 0 else []:
            h, who, subj = (line.split("\x01", 2) + ["", ""])[:3]
            side[h] = (who, subj)
    base = None
    items = []
    for sha, parents, by, subj, body in recs:
        ps = parents.split()
        if len(ps) >= 2:
            who, ssub = side.get(ps[1], ("", ""))
            m = BACK_MERGE.match(subj)
            if m and not any(x.strip() and not x.strip().startswith("#") and not TRAILER.match(x.strip()) for x in body.splitlines()):
                base = base or _base_names(folder)
                if m.group(1) in base:
                    rc3, brought = git(folder, "log", "--no-merges", "--reverse", "--format=%H%x01%an%x01%s", f"{ps[0]}..{ps[1]}", t=30)
                    rows = [l.split("\x01", 2) for l in brought.splitlines()] if rc3 == 0 else []
                    rows = [r for r in rows if len(r) == 3]
                    if rows:
                        items += [{"sha": h[:10], "text": t.strip()[:160], "by": a} for h, a, t in rows[:50]]
                        continue
            subj = _title(subj, body, ssub)
            by = who or by
        items.append({"sha": sha[:10], "text": subj.strip()[:160], "by": by})
    return items[-limit:]
