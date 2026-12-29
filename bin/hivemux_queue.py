"""The integration queue of a team: roles drop finished work in, hivemux stacks it in arrival order, tests the tip once,
ships a batch at a time, runs each piece's own checks once the build is live, and tells only the role a result is about.
Nothing here knows a git host, a CI or a language: the test, ship and ready steps are commands the project gives
(team.toml [queue]); a role's own patch is a plain diff. Called by bin/hivemux-team (queue ...).
팀의 통합 줄: 역할이 끝낸 일을 넣으면 hivemux 가 들어온 차례로 쌓고, 끝(tip) 을 한 번 시험하고, 한 묶음씩 배포하고, 빌드가 뜬 뒤
조각마다의 확인을 돌리고, 결과와 관계있는 역할에게만 알린다. git 호스트, CI, 언어는 모른다: 시험, 배포, 준비 확인은 프로젝트가
주는 명령이다 (team.toml [queue]). 역할의 일은 평범한 diff 다.

.hivemux/queue/<role>__<task>.patch + .msg   the msg is written last: it marks the piece ready. First line "Fix: …" (the
                                             commit subject), the body is kept, lines "Check: <command>" are taken out and
                                             run after the build is live (BASE_URL and BUILD in their environment)
                                             msg 를 나중에 쓴다 = 준비 끝. 첫 줄은 커밋 제목, "Check: 명령" 줄은 커밋 글에서 빼고 배포 뒤 돌린다
.hivemux/queue/rejected/  done/  results/<role>.md  state.json
[queue] in team.toml: test, ship, ready, sync, base, url, lane, qa (roles), tip (worktree path), trailer, ready_timeout, test_timeout,
batch + every (minutes): ship at `batch` stacked pieces or `every` minutes after the last ship started (off when batch is 0/absent),
[queue.lanes.<lane>] require = [cmds] (run on the stacked tip before that lane ships; one failing holds the ship), watches marked
`--blocks <lane>` hold it while they fail until `queue override <check> --reason` (recorded, shown on the deploy line; off unless set),
keep_branches (never deleted), branch_prefix (the only branches that may be deleted). A ship command may write the branch names
it pushed (one per line) to $QUEUE_BRANCHES: they are deleted on the remote once the ship succeeded (guard: default, keep_branches, protected).
generated (globs): files no piece brings, they are left out when a piece is applied; regen: a command run on the stacked tip,
its changes committed as "Regenerate generated files" (a failing regen counts as a failing test).
A failing test pulls the piece it points at (else the newest); a failing ship pulls the one piece whose file the end of its
output names and ships the rest, only when `sync` + `base` show the base has not moved (nothing went out); else the batch waits (retry_after).
"""
import fcntl, json, os, re, shlex, shutil, subprocess, sys, threading, time

CHECK = re.compile(r"^\s*Check:\s*(.+?)\s*$")


def sh(cmd, cwd, timeout, env=None):
    try:
        p = subprocess.Popen(["/bin/sh", "-c", cmd], cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             env={**os.environ, **(env or {})}, start_new_session=True)
    except OSError as e:
        return 127, str(e)
    try:
        out, _ = p.communicate(timeout=timeout)
        return p.returncode, out.decode("utf-8", "replace")
    except subprocess.TimeoutExpired as e:
        try:
            os.killpg(p.pid, 9)         # the whole group, not only the shell: no orphan keeps running / 셸만이 아니라 그룹 전체
        except OSError:
            pass
        try:
            out, _ = p.communicate(timeout=5)
        except subprocess.TimeoutExpired as e2:
            out = e2.output or e.output
            p.stdout.close()
        return 124, (out or b"").decode("utf-8", "replace") + "\n(timed out)"


STAGE_TIMEOUT = {"test": ("test_timeout", 3600), "ship": ("ship_timeout", 3600), "ready": ("ready_timeout", 1200),
                 "verify": ("check_timeout", 900), "regen": ("regen_timeout", 1800), "stack": ("regen_timeout", 1800)}
DROP = ("stage", "item", "since", "beat")


class _StateLock:
    """One flock around every write of state.json (any process, any thread: each open is its own lock) / state.json 쓰기마다 flock 하나"""
    def __init__(self, qdir):
        self.qdir = qdir

    def __enter__(self):
        self.f = open(os.path.join(self.qdir, "state.lock"), "a")
        fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *a):
        self.f.close()


def _save(qdir, st):
    """Whole-state write; the caller holds the lock or is a lone writer. The tmp name is its own, so two writers never share it"""
    tmp = os.path.join(qdir, f"state.json.{os.getpid()}.{threading.get_ident()}.tmp")
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.replace(tmp, os.path.join(qdir, "state.json"))


def _load(qdir):
    try:
        with open(os.path.join(qdir, "state.json")) as f:
            st = json.load(f)
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def bump(qdir, lane=""):
    """A deploy record of the queue's own lane moved: the stage is alive. Only the beat changes, read fresh under the lock, so a stage change
    made at the same moment is never written back old / 큐의 배포 기록이 움직였다: 단계는 살아 있다. 하트비트만 새로 읽어 바꾼다"""
    with _StateLock(qdir):
        st = _load(qdir)
        if st.get("stage") and not run_died(qdir, st):
            st["beat"] = int(time.time())
            _save(qdir, st)


def run_died(qdir, st=None):
    """True when a stage is set but the run that set it is gone (killed, reboot): its pid is dead, or (no pid known) nobody holds run.lock.
    The pid is judged first so a run starting at this instant is never met by a lock probe / 단계는 있는데 그 실행이 없다"""
    st = _load(qdir) if st is None else st
    if not st.get("stage"):
        return False
    m = re.match(r"^(\d+)-", str(st.get("run_id") or ""))
    if m:
        try:
            os.kill(int(m[1]), 0)
            return False
        except ProcessLookupError:
            return True
        except OSError:
            return False
    try:
        fd = open(os.path.join(qdir, "run.lock"), "a")
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False
    finally:
        fd.close()


def clear_dead(qdir):
    """Drop the stage a dead run left, under run.lock so a starting run is not hit; the stage's name, or "" / 죽은 실행이 남긴 단계를 지운다"""
    try:
        fd = open(os.path.join(qdir, "run.lock"), "a")
    except OSError:
        return ""
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fd.close()
        return ""
    try:
        with _StateLock(qdir):
            st = _load(qdir)
            old = st.get("stage") or ""
            if old:
                for k in DROP:
                    st.pop(k, None)
                _save(qdir, st)
        return old
    finally:
        fd.close()


def git(d, *a, check=False, env=None):
    r = subprocess.run(["git", "-C", d, *a], capture_output=True, text=True, stdin=subprocess.DEVNULL, env={**os.environ, **(env or {})})
    return r.returncode, (r.stdout + ("" if r.returncode == 0 else r.stderr)).strip()


def parse_msg(text):
    """(subject, body, [checks]) / 제목, 본문, 확인 명령들"""
    lines = text.strip("\n").splitlines()
    subject = lines[0].strip() if lines else ""
    checks, body = [], []
    for l in lines[1:]:
        m = CHECK.match(l)
        (checks if m else body).append(m.group(1) if m else l.rstrip())
    return subject, "\n".join(body).strip("\n"), checks


def normalize(subject, body, trailer=""):
    """The commit text: subject, blank, body, one trailer block; trailers a role typed are dropped when the team names one
    커밋 글. 팀이 서명 줄을 정하면 역할이 쓴 서명 줄은 빼고 그것 하나만 단다"""
    if trailer:
        body = "\n".join(l for l in body.splitlines() if not re.match(r"^(Co-Authored-By|Signed-off-by|Generated with|🤖)", l.strip(), re.I)).strip("\n")
    return subject + ("\n\n" + body if body else "") + ("\n\n" + trailer if trailer else "") + "\n"


class Queue:
    def __init__(self, folder, cfg, tip_path, say=None, deploy=None, log=None, blocked=None):
        self.folder, self.cfg, self.tip = folder, cfg, tip_path
        self.blocked = blocked or (lambda lane: [])          # failing watches that block a lane: [(name, failed_at, line)] / 레인을 막는 감시
        self.base_name = "main"
        self.q = os.path.join(folder, ".hivemux", "queue")
        self.say = say or (lambda role, text: None)          # tell a role / 역할에게 알림
        self.deploy = deploy or (lambda *a, **k: None)       # record a stage / 단계 기록
        self.run_id = ""
        self.shown = []                                      # open rejects shown by the last submit / 마지막 제출이 보여 준 열린 반려
        self.logf = log or (lambda s: print(s, flush=True))
        for d in ("rejected", "done", "results"):
            os.makedirs(os.path.join(self.q, d), exist_ok=True)

    # ── files ──
    def state(self):
        try:
            with open(os.path.join(self.q, "state.json")) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def save_state(self, st):
        with _StateLock(self.q):
            _save(self.q, st)

    def sh(self, cmd, cwd, timeout, env=None):
        """sh() with a heartbeat every 30 s while it runs: a live process is not silent / 도는 동안 30초마다 하트비트"""
        done = threading.Event()

        def pulse():
            while not done.wait(30):
                try:
                    self.beat()
                except Exception:
                    pass
        t = threading.Thread(target=pulse, daemon=True)
        t.start()
        try:
            return sh(cmd, cwd, timeout, env)
        finally:
            done.set()
            t.join()                # a beat in flight ends before the next stage is written / 진행 중인 하트비트는 다음 단계 전에 끝난다

    def stage(self, name, item=""):
        """Heartbeat: the queue is in this stage now (an empty name = idle). The time each stage took is kept (last 5) for the stall rule
        하트비트: 이제 이 단계. 빈 이름이면 쉬는 중. 단계마다 걸린 시간 5개를 멈춤 판정에 쓴다"""
        now = int(time.time())
        with _StateLock(self.q):            # read, change, write as one step: a beat cannot slip in between / 읽고 바꾸고 쓰기를 한 걸음으로
            st = self.state()
            old = st.get("stage")
            if old and st.get("since") and (not self.run_id or st.get("run_id") == self.run_id):
                secs = st.setdefault("stage_secs", {}).setdefault(old, [])
                secs.append(max(0, now - int(st["since"])))
                del secs[:-5]
            if name:
                st.update({"stage": name, "item": item or st.get("item", ""), "since": now, "beat": now})
            else:
                for k in ("stage", "item", "since", "beat"):
                    st.pop(k, None)
            _save(self.q, st)

    def beat(self):
        with _StateLock(self.q):
            st = self.state()
            if st.get("stage"):
                st["beat"] = int(time.time())
                _save(self.q, st)

    def on_main(self, sha):
        """Is sha on the remote base branch, as the remote has it now? None when it cannot be told (no remote, off) / 원격 기준 브랜치에 있나. 모르면 None"""
        if self.cfg.get("main_check") is False:
            return None
        base = self.cfg.get("base") or ""
        if not base:
            rc, ref = git(self.folder, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
            base = ref.split("/", 1)[1] if rc == 0 and "/" in ref else ""
        base = base.split("/", 1)[1] if base.startswith("origin/") else base
        self.base_name = base or "main"
        if not base or git(self.folder, "fetch", "-q", "origin", base)[0]:
            return None
        rc, head = git(self.folder, "rev-parse", "--short", "origin/" + base)
        if rc:
            return None
        ok = git(self.folder, "merge-base", "--is-ancestor", sha, "origin/" + base)[0] == 0
        if not ok:          # a squash or rebase merge: every change of the tip is on the base already / 스쿼시·리베이스 머지도 들어간 것으로 센다
            rc, cherry = git(self.folder, "cherry", "origin/" + base, sha)
            ok = rc == 0 and not any(x.startswith("+") for x in cherry.splitlines())
            if not ok:      # a squash of several pieces: the files the tip changed since it left the base are the same on the base / 여러 조각을 한 번에 스쿼시한 경우
                rc, fork = git(self.folder, "merge-base", "origin/" + base, sha)
                rc2, files = git(self.folder, "diff", "--name-only", "-z", fork, sha) if rc == 0 else (1, "")
                names = [x for x in files.split("\0") if x]
                ok = rc2 == 0 and bool(names) and git(self.folder, "diff", "--quiet", "origin/" + base, sha, "--", *[":(literal)" + x for x in names])[0] == 0
        return head if ok else False

    def pending(self):
        """[(role, task, patch path, msg path)] ready ones, in the order the msg arrived / 준비된 것, msg 가 온 차례"""
        out = []
        for n in os.listdir(self.q):
            if n.endswith(".msg") and "__" in n and os.path.exists(os.path.join(self.q, n[:-4] + ".patch")):
                role, _, task = n[:-4].partition("__")
                m = os.path.join(self.q, n)
                out.append((os.path.getmtime(m), role, task, os.path.join(self.q, n[:-4] + ".patch"), m))
        return [x[1:] for x in sorted(out)]

    def result(self, role, text, notify=True):
        with open(os.path.join(self.q, "results", role + ".md"), "a") as f:
            f.write(f"- {time.strftime('%F %T')} {text}\n")
        if notify:
            self.say(role, text)

    def put_away(self, e, where, why=""):
        role, task, patch, msg = e
        for p in (patch, msg):
            if os.path.exists(p):
                shutil.move(p, os.path.join(self.q, where, os.path.basename(p)))
        if why:
            open(os.path.join(self.q, where, f"{role}__{task}.why"), "w").write(why)

    def reject_hint(self, task):
        """What a rejected piece's role is told it can do: both ways out, exact commands / 돌려보낸 조각의 두 가지 길"""
        return (f" It stays open until you submit again under the same name ({task}) or name it: queue submit <new> --resends {task}; "
                f"or drop it: queue drop {task} --reason superseded:<name> (or a text).")

    def open_rejects(self):
        """[(role, task)] sent back and not yet re-sent by name or dropped / 돌려보낸 채 열린 것"""
        d = os.path.join(self.q, "rejected")
        return sorted(tuple(n[:-6].partition("__")[::2]) for n in os.listdir(d) if n.endswith(".patch") and "__" in n)

    def close_reject(self, role, task, how, reason=""):
        """Move a rejected piece out of the open ones (kept in rejected/closed/) and record how; False if there is none / 닫는다"""
        d = os.path.join(self.q, "rejected")
        stem = f"{role}__{task}"
        if not os.path.exists(os.path.join(d, stem + ".patch")):
            return False
        done = os.path.join(d, "closed")
        os.makedirs(done, exist_ok=True)
        stamp = str(int(time.time()))
        for ext in (".patch", ".msg", ".why"):
            p = os.path.join(d, stem + ext)
            if os.path.exists(p):
                shutil.move(p, os.path.join(done, f"{stem}.{stamp}{ext}"))
        import hivemux_logs
        hivemux_logs.append(os.path.join(done, "closed.log"), f"{stamp}\t{role}\t{task}\t{how}\t{' '.join(str(reason).split())}")
        import hivemux_inbox
        hivemux_inbox.Inbox(self.folder).close_queue_notices(role, task)       # the role's reject notice is settled with it / 알림도 같이 끝
        return True

    def resent_by(self, role):
        """{task: {tasks that re-sent it under another name}} from closed.log: the explicit --resends links, nothing guessed"""
        links = {}
        import hivemux_logs
        try:
            for line in hivemux_logs.lines(os.path.join(self.q, "rejected", "closed", "closed.log")):
                p = line.rstrip("\n").split("\t")
                if len(p) >= 5 and p[1] == role and p[3] == "resent" and p[4] and p[4] != p[2]:
                    links.setdefault(p[2], set()).add(p[4])
        except OSError:
            pass
        return links

    def open_in_chain(self, role, name):
        """The open rejects of `role` that `name` stands for: itself if open, else those reached through its recorded re-sends / 이름이 가리키는 열린 것"""
        links, seen, todo, found = self.resent_by(role), set(), [name], []
        while todo:
            n = todo.pop()
            if n in seen:
                continue
            seen.add(n)
            if os.path.exists(os.path.join(self.q, "rejected", f"{role}__{n}.patch")):
                found.append(n)
            todo.extend(sorted(links.get(n, ())))
        return found

    def drop(self, role, task, reason):
        """The role gives up a rejected piece: a reason is required and recorded / 이유를 적어 버린다"""
        if not str(reason or "").strip():
            raise ValueError("drop needs --reason superseded:<name> or a text")
        if not self.close_reject(role, task, "dropped", reason):
            raise ValueError(f"no rejected piece of {role} named {task}")

    # ── submit (a role) ──
    def open_reject_titles(self):
        """[(role, task, title)] of this queue's open rejects; title = the piece's first message line / 열린 반려와 제목"""
        out = []
        for role, task in self.open_rejects():
            try:
                with open(os.path.join(self.q, "rejected", f"{role}__{task}.msg")) as f:
                    title = f.readline().strip()
            except OSError:
                title = ""
            out.append((role, task, title))
        return out

    def shown_hint(self, role, shown):
        """The lines a role is shown on submit when this team has open rejects; own pieces carry the exact --resends command / 제출 때 보여 줄 글"""
        if not shown:
            return []
        lines = ["Open rejected pieces in this team (submit still went through):"]
        lines += [f"  {r}/{t} — {title}" + (f"   → --resends {t}" if r == role else "") for r, t, title in shown]
        lines.append("If this re-sends one of yours, submit with --resends <name>; if it is new work, with --new.")
        return lines

    def record_submit(self, role, task, mode, resends=(), shown=()):
        """One line per submit in queue/submits.log: mode linked | new | shown-not-linked | none, so a replay tells shown-and-declined from never-shown"""
        row = [int(time.time()), role, task, mode, ",".join(resends), ",".join(f"{r}/{t}" for r, t, _ in shown)]
        with open(os.path.join(self.q, "submits.log"), "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.write("\t".join(str(x).replace("\t", " ").replace("\n", " ") for x in row) + "\n")

    def submit(self, role, task, work_dir, message, checks=(), resends="", new=False):
        """Write the role's finished commits as a diff, then the msg (last: it marks the piece ready) / 역할이 끝낸 커밋을 diff 로"""
        if not re.fullmatch(r"[A-Za-z0-9._-]+", task) or not re.fullmatch(r"[A-Za-z0-9._-]+", role):
            raise ValueError("task and role: letters, digits, . _ -")
        if git(work_dir, "status", "--porcelain")[1]:
            raise ValueError("commit your changes first: the diff is made from commits")
        rc, mb = git(work_dir, "merge-base", "HEAD", self.tip_base())
        if rc:
            raise ValueError("no common history with the queue's base: " + mb)
        d = subprocess.run(["git", "-C", work_dir, "diff", "--binary", mb, "HEAD"], capture_output=True).stdout
        if not d.strip():
            raise ValueError("nothing to send: no commits since " + mb[:8])
        parents = []                                           # several parents: --resends a,b / 여러 부모는 쉼표로
        for name in [x for x in re.split(r"[,\s]+", resends or "") if x]:
            heads = self.open_in_chain(role, name) if re.fullmatch(r"[A-Za-z0-9._-]+", name) else []
            if not heads:
                raise ValueError(f"no rejected piece of {role} named {name}")      # loud: a wrong name closes nothing
            parents += [h for h in heads if h not in parents]
        same = os.path.exists(os.path.join(self.q, "rejected", f"{role}__{task}.patch"))
        shown = [] if parents or same or new else self.open_reject_titles()
        stem = os.path.join(self.q, f"{role}__{task}")
        open(stem + ".patch", "wb").write(d)
        text = message.strip() + "".join(f"\nCheck: {c}" for c in checks) + "\n"
        open(stem + ".msg", "w").write(text)
        for name in parents:
            self.close_reject(role, name, "resent", task)
        self.close_reject(role, task, "resent", task)          # the same name again / 같은 이름으로 다시
        self.shown = shown
        self.record_submit(role, task, "linked" if parents or same else "new" if new else "shown-not-linked" if shown else "none", parents, shown)
        return stem

    def tip_base(self):
        """The commit a batch starts from: the project's `base` ref, else the last shipped one, else the work_dir's HEAD"""
        b = self.cfg.get("base")
        if b:
            rc, sha = git(self.folder, "rev-parse", b)
            if rc == 0:
                return sha
        return self.state().get("shipped") or "HEAD"

    # ── run ──
    def ensure_tip(self, start):
        if not os.path.isdir(self.tip):
            os.makedirs(os.path.dirname(self.tip), exist_ok=True)
            rc, out = git(self.folder, "worktree", "add", "-f", "-B", "queue/tip", self.tip, start)
            if rc:
                raise RuntimeError("cannot make the tip worktree: " + out)
        git(self.tip, "reset", "--hard", "-q", start)
        git(self.tip, "clean", "-fdq", "-e", "node_modules")

    def stack(self, start, entries):
        """Apply each piece on `start` in order; one that conflicts goes back to its role. Returns the ones applied / 쌓는다"""
        self.ensure_tip(start)
        applied = []
        excl = [f"--exclude={g}" for g in self.generated()]
        for e in entries:
            role, task, patch, msg = e
            with open(msg) as f:
                subject, body, checks = parse_msg(f.read())
            rc, out = git(self.tip, "apply", "--3way", "--index", *excl, patch)
            if rc:
                git(self.tip, "reset", "--hard", "-q")
                self.put_away(e, "rejected", out)
                self.result(role, f"queue: {task} was rejected, it does not apply on top of what is already queued ({out.splitlines()[0][:160] if out else 'conflict'}). Rebase on the latest, then submit again." + self.reject_hint(task))
                continue
            files = git(self.tip, "diff", "--cached", "--name-only", "-z")[1].split("\0")
            rc, out = git(self.tip, "-c", f"user.name={role}", "-c", f"user.email={role}@hivemux.local", "commit", "-q", "--allow-empty", "-m",
                          normalize(subject, body, self.cfg.get("trailer", "")))
            if rc:
                self.put_away(e, "rejected", out)
                self.result(role, f"queue: {task} could not be committed: {out[:200]}")
                continue
            applied.append({"e": e, "subject": subject, "checks": checks, "files": files})
        return applied

    def generated(self):
        """The globs, read as .gitignore does: one without '/' matches at any depth"""
        g = self.cfg.get("generated") or []
        g = g.split() if isinstance(g, str) else [x for x in g if x]
        return [y for x in g for y in ([x] if "/" in x else [x, "**/" + x])]

    def regen(self):
        """Run `regen` on the tip and commit what it changed: only the `generated` files when they are named, else all
        that git does not ignore. (rc, output)"""
        cmd = self.cfg.get("regen")
        if not cmd:
            return 0, ""
        rc, out = self.sh(cmd, self.tip, int(self.cfg.get("regen_timeout", 1800)))
        if rc:
            return rc, out
        for spec in [":(glob)" + x for x in self.generated()] or ["."]:   # one by one: a glob that matches nothing fails the whole add
            git(self.tip, "add", "-A", "--", spec)
        if git(self.tip, "diff", "--cached", "--quiet")[0]:
            rc, err = git(self.tip, "-c", "user.name=hivemux", "-c", "user.email=queue@hivemux.local", "commit", "-q", "-m",
                          normalize("Regenerate generated files", "", self.cfg.get("trailer", "")))
            if rc:
                return rc, out + "\n" + err
        return 0, out

    def named(self, applied, output, only=False):
        """The newest piece that changed a file the output names, else None. only: None unless exactly one piece is named"""
        out = output.replace(os.path.realpath(self.tip) + "/", "").replace(self.tip.rstrip("/") + "/", "")
        out = re.sub(r"(?<![\w.])\./", "", out)
        # the whole path, not a part of a longer one (node_modules/x/package.json is not package.json)
        hit = [a for a in applied if any(f and re.search(r"(?<![\w./-])" + re.escape(f) + r"(?![\w/-])", out) for f in a["files"])]
        if not hit or (only and len(hit) > 1):
            return None
        return hit[-1]

    def base_moved(self, start):
        """After a failed ship: did the base move from where the batch started (a push that went through before the
        failure)? None unless `sync` and `base` let it see the remote: then nothing is pulled"""
        b = self.cfg.get("base")
        if not b or not self.cfg.get("sync"):
            return None
        self.sh(self.cfg["sync"], self.folder, 300)
        rc, sha = git(self.folder, "rev-parse", b)
        return None if rc else sha != start

    def culprit(self, applied, output):
        """The piece a failed test points at: the one it names, else the newest"""
        return self.named(applied, output) or applied[-1]

    def pull(self, bad, entries, out, why):
        """Take a piece out of the batch and tell its role; returns the entries left"""
        tail = out.strip()[-400:]
        self.put_away(bad["e"], "rejected", tail)
        self.result(bad["e"][0], f"queue: {bad['e'][1]} was pulled from the batch, {why}: …{tail}" + self.reject_hint(bad["e"][1]))
        return [e for e in entries if e is not bad["e"] and os.path.exists(e[2])]

    def build(self, start, entries):
        """Stack, regenerate, test; a failing piece is pulled and the rest stacked again. (applied, entries, why)"""
        for _ in range(len(entries) + 1):
            self.stage("stack", ", ".join(f"{e[0]}:{e[1]}" for e in entries)[:200])
            applied = self.stack(start, entries)
            if not applied:
                return None, entries, "nothing applied"
            self.stage("regen")
            rc, out = self.regen()
            if rc == 0 and self.cfg.get("test"):
                self.stage("test")
                rc, out = self.sh(self.cfg["test"], self.tip, int(self.cfg.get("test_timeout", 3600)))
            if rc == 0:
                return applied, entries, ""
            entries = self.pull(self.culprit(applied, out), entries, out, "the tip test failed with it")
            if not entries:
                return None, entries, "all pulled"
        return None, entries, "test kept failing"

    def run(self):
        lock = open(os.path.join(self.q, "run.lock"), "a")
        for k in range(21):                 # a probe of run_died() may hold the lock for an instant: try for ~2 s before "busy" / 확인용 잠금이 잠깐 잡을 수 있다
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if k == 20:
                    return "busy"
                time.sleep(0.1)
        try:
            st = self.state()                       # a stage left by a run that died is dropped, not counted / 죽은 실행이 남긴 단계는 버린다
            for k in DROP:
                st.pop(k, None)
            self.run_id = f"{os.getpid()}-{int(time.time() * 1000)}"
            st["run_id"] = self.run_id
            self.save_state(st)
            self.recheck_unseen()
            return self._run()
        finally:
            self.stage("")

    def lane_conf(self, lane):
        c = (self.cfg.get("lanes") or {}).get(lane)
        return c if isinstance(c, dict) else {}

    def overridden(self, lane):
        """The blocking checks that are let through by an override, as a line for the deploy record / 덮어쓰고 나가는 확인"""
        over = self.state().get("overrides") or {}
        return "; ".join(f"override {n}: {over[n].get('reason', '')}" for n, at, _ in self.blocked(lane)
                         if n in over and over[n].get("at_fail") == at)[:200]

    def _bad_items(self, lane):
        over = self.state().get("overrides") or {}
        return [(n, at, line) for n, at, line in self.blocked(lane) if not (n in over and over[n].get("at_fail") == at)]

    def watch_bad(self, lane):
        """The failing blocking watches of a lane that no override covers / 덮어쓰지 않은 막는 감시"""
        return [f"{n} fails: {line}" for n, at, line in self._bad_items(lane)]

    def watch_key(self, lane):
        """What one watch failure is, whatever its first output line says: name and the time it began / 한 번의 실패는 이름과 시작 시각으로 본다"""
        return ",".join(f"{n}@{at}" for n, at, _ in self._bad_items(lane))

    def hold(self, lane, batch, why, how, key=""):
        """Tell lead and qa once for a batch and a failure (key; the text when none); the hold is kept in state for the status line
        / 같은 묶음, 같은 실패는 한 번만 알린다"""
        key = key or why
        with _StateLock(self.q):
            st = self.state()
            failed = st.get("gate_failed") or {}
            first = failed.get("batch") != batch or (failed.get("key") or failed.get("why")) != key
            st["gate_failed"] = {"batch": batch, "why": why, "at": int(time.time()), "how": how, "key": key,
                                 "pending": getattr(self, "_pending", "")}
            _save(self.q, st)
        if first:
            self.tell_leads(f"queue: lane {lane} holds the ship: {why[:300]}. A blocking check is let through only with "
                            f"`hivemux team queue override <check> --reason '…'`")
        return first

    def lane_gate(self, lane, batch, env=None):
        """C, ship gate of a lane (off unless the lane has `require` or a watch is marked --blocks <lane>): a failing blocking watch
        (until `queue override <check> --reason`) or a failing `require` command on the stacked tip holds the ship. "" = may ship
        레인의 배포 관문: 막는 감시가 실패 중이거나 require 명령이 실패하면 배포하지 않는다. 빈 문자열이면 나가도 된다"""
        bad = self.watch_bad(lane)
        how, key = "watch", self.watch_key(lane)
        self._gate_key = key
        req = self.lane_conf(lane).get("require") or []
        req = [req] if isinstance(req, str) else [c for c in req if isinstance(c, str)]
        failed = self.state().get("gate_failed") or {}
        if not bad and req:
            how = "require"
            if failed.get("batch") == batch and failed.get("how") == "require" and time.time() - failed.get("at", 0) < int(self.cfg.get("retry_after", 900)):
                self._gate_key = failed.get("key", "")
                return failed["why"]            # not every two minutes / 2분마다 되풀이하지 않는다
            for c in req:
                rc, out = self.sh(c, self.tip, int(self.lane_conf(lane).get("require_timeout", 900)), dict(env or {}, QUEUE_LANE=lane))
                if rc:
                    bad = [f"{c}: …{out.strip()[-300:]}"]
                    key = f"{c}#{rc}"
                    break
        if not bad:
            if failed:
                with _StateLock(self.q):
                    st = self.state()
                    st.pop("gate_failed", None)
                    _save(self.q, st)
            return ""
        why = "; ".join(bad)
        self._gate_key = key
        self.hold(lane, batch, why, how, key)
        return why

    def override(self, name, reason, who=""):
        """Let one failing blocking check through, once for the failure it has now; recorded and shown on the deploy line. A reason is required
        막는 확인 하나를 지금의 실패에 한해 통과시킨다. 이유를 적고 기록한다"""
        reason = (reason or "").strip()
        if not reason:
            raise ValueError("a reason is required: --reason '<text>'")
        lane = self.cfg.get("lane", "dev")
        now = [(n, at) for n, at, _ in self.blocked(lane)]
        hit = next((at for n, at in now if n == name), None)
        if hit is None:
            raise ValueError(f"{name} is not a failing check that blocks lane {lane}")
        with _StateLock(self.q):
            st = self.state()
            st.setdefault("overrides", {})[name] = {"reason": reason, "at": int(time.time()), "at_fail": hit, "by": who}
            st.pop("gate_failed", None)
            _save(self.q, st)
        self.tell_leads(f"queue: {who or 'someone'} let the failing check {name} through for lane {lane}: {reason}")

    def tell_leads(self, note):
        for r in dict.fromkeys(([self.cfg["lead"]] if self.cfg.get("lead") else []) + list(self.cfg.get("qa", []))):
            self.result(r, note)

    def recheck_unseen(self):
        """A ship whose tip was not on the base yet (an async merge): look again each run, say "on main" once, give up after main_wait seconds.
        Kept by release name, so a second unseen ship does not replace the first"""
        st = self.state()
        left = st.get("unseen")
        if not isinstance(left, dict) or not left:
            return
        done = []
        for rel, u in left.items():
            if not isinstance(u, dict) or "tip" not in u or "at" not in u:     # an old shape: dropped, never an error
                done.append(rel)
                continue
            head = self.on_main(u["tip"])
            if head is None:
                continue
            if head:
                self.tell_leads(f"queue: {rel} is on {self.base_name} now")
            elif time.time() - u["at"] > float(self.cfg.get("main_wait") or 3600):
                self.tell_leads(f"queue: {rel} is still not on {self.base_name} after {int((time.time() - u['at']) / 60)} min")
            else:
                continue
            done.append(rel)
        if done:
            st = self.state()
            for rel in done:
                (st.get("unseen") or {}).pop(rel, None)
            self.save_state(st)

    def _run(self):
        entries = self.pending()
        lane = self.cfg.get("lane", "dev")
        bad = self.watch_bad(lane)
        failed = self.state().get("gate_failed") or {}
        if not bad and failed.get("how") == "watch":      # the watch passed, or was overridden: no stale "held" / 통과했으면 막힘 표시를 지운다
            with _StateLock(self.q):
                st = self.state()
                if (st.get("gate_failed") or {}).get("how") == "watch":
                    st.pop("gate_failed", None)
                    _save(self.q, st)
            failed = {}
        if not entries:
            return "idle"
        wait = self.gate(entries)
        if wait:
            return wait
        if bad:                       # held before stacking: no build, no test, one card, no note every two minutes / 쌓기 전에 막는다
            why = "; ".join(bad)
            key = self.watch_key(lane)
            first_hold = self.hold(lane, "", why, "watch", key)
            card = ["", key]
            if self.state().get("gate_card") != card:
                rel = "held-" + key.split(",")[0].replace("@", "-")      # the failure's own id: HEAD may be a release that just went out / 실패 자기 id: HEAD 는 방금 나간 릴리스일 수 있다
                self.deploy(lane, rel, "commit", "done")
                self.deploy(lane, rel, "deploy", "fail", detail="gate: " + why[:150])
                with _StateLock(self.q):
                    st = self.state()
                    st["gate_card"] = card
                    _save(self.q, st)
            return "gate blocks: " + why[:120]
        # a held require batch is not stacked and tested again before retry_after / 막힌 require 묶음은 다시 쌓지 않는다
        self._pending = ",".join(f"{e[0]}__{e[1]}:{int(os.path.getmtime(e[3]))}" for e in entries if os.path.exists(e[3]))
        if (failed.get("how") == "require" and failed.get("pending") == self._pending
                and time.time() - failed.get("at", 0) < int(self.cfg.get("retry_after", 900))):
            return "gate blocks: " + failed.get("why", "")[:120]
        if self.cfg.get("sync"):
            self.sh(self.cfg["sync"], self.folder, 300)
        start = self.tip_base()
        if start == "HEAD":
            start = git(self.folder, "rev-parse", "HEAD")[1]
        while True:      # ends: each pass that does not return pulls a piece
            applied, entries, why = self.build(start, entries)
            if not applied:
                return why
            r = self.ship(start, applied)
            if isinstance(r, str):
                return r
            entries = self.pull(r[0], entries, r[1], "shipping failed on a file it changed")
            if not entries:
                return "all pulled"

    def ship(self, start, applied):
        """Ship the stacked tip, wait for the build, run the pieces' checks. A string says how it ended; (piece, output)
        when the ship failed on a piece's file"""
        tip = git(self.tip, "rev-parse", "HEAD")[1]
        # the same pieces, not the same sha: the commit time makes a new sha at each stacking / 같은 조각들인지로 본다, sha 는 쌓을 때마다 바뀐다
        batch = ",".join(f"{a['e'][0]}__{a['e'][1]}:{int(os.path.getmtime(a['e'][3]))}" for a in applied)
        failed = self.state().get("ship_failed") or {}
        if failed.get("batch") == batch and time.time() - failed.get("at", 0) < int(self.cfg.get("retry_after", 900)):
            return "waiting after a failed ship"      # not every two minutes / 2분마다 되풀이하지 않는다
        lane = self.cfg.get("lane", "dev")
        rel = tip[:8]
        env = {"QUEUE_TIP": tip, "QUEUE_BASE": start, "QUEUE_SUBJECTS": "\n".join(a["subject"] for a in applied)}
        if self.cfg.get("url"):
            env["BASE_URL"] = self.cfg["url"]
        why = self.lane_gate(lane, batch, env)
        if why:                       # one card per batch and failure; ship_now and the clock stay / 묶음과 실패마다 카드 하나
            card = [batch, getattr(self, "_gate_key", "") or why]
            if self.state().get("gate_card") != card:
                self.deploy(lane, rel, "commit", "done", items=[a["subject"] for a in applied])
                self.deploy(lane, rel, "deploy", "fail", detail="gate: " + why[:150])
                with _StateLock(self.q):
                    st = self.state()
                    st["gate_card"] = card
                    _save(self.q, st)
            return "gate blocks: " + why[:120]
        with _StateLock(self.q):
            st = self.state()
            st["last_start"] = int(time.time())
            st.pop("ship_now", None)
            st.pop("gate_card", None)
            _save(self.q, st)
        ov = self.overridden(lane)
        self.deploy(lane, rel, "commit", "done", items=[a["subject"] for a in applied], detail=ov)      # an override stays on the release / 덮어쓴 사실은 기록에 남는다
        branches_out = os.path.join(self.q, "branches.txt")
        if os.path.exists(branches_out):
            os.remove(branches_out)
        env["QUEUE_BRANCHES"] = branches_out
        if self.cfg.get("ship"):
            self.stage("ship")
            self.deploy(lane, rel, "deploy", "run", detail=ov)
            rc, out = self.sh(self.cfg["ship"], self.tip, int(self.cfg.get("ship_timeout", 3600)), env)
            if rc:
                self.deploy(lane, rel, "deploy", "fail", detail=out.strip()[-160:])
                # the error is at the end; a log listing every uploaded file must not blame anyone
                bad = self.named(applied, "\n".join(out.strip().splitlines()[-40:]), only=True)
                moved = self.base_moved(start)
                if bad and moved is False:
                    return bad, out
                st = self.state()
                st["ship_failed"] = {"batch": batch, "tip": tip, "at": int(time.time()), "out": out.strip()[-400:]}
                self.save_state(st)
                for r in self.cfg.get("qa", []):
                    self.result(r, f"queue: shipping {rel} failed: …{out.strip()[-200:]}")
                for a in applied:
                    if a is bad:      # named, but it may be live: the base moved, or the queue cannot see the remote
                        how = "the base moved while shipping" if moved else "the queue cannot see the remote (no sync + base)"
                        self.result(a["e"][0], f"queue: shipping the batch with {a['e'][1]} failed on a file it changed; {how}, so it may be live already: …{out.strip()[-200:]}")
                    else:
                        self.result(a["e"][0], f"queue: shipping the batch with {a['e'][1]} failed (not your patch's fault unless it says so): …{out.strip()[-200:]}", notify=False)
                return "ship failed"
            head = self.on_main(tip)       # K3: the remote's own base branch says so, not a role's words
            if head is False and self.cfg.get("main_check") == "block":
                self.deploy(lane, rel, "deploy", "fail", detail=f"not on {self.base_name}")
                st = self.state()
                st["ship_failed"] = {"batch": batch, "tip": tip, "at": int(time.time()), "out": f"the ship command ended well but the tip is not on the remote base branch {self.base_name}"}
                self.save_state(st)
                for r in self.cfg.get("qa", []):
                    self.result(r, f"queue: shipping {rel} ended well, but it is not on the remote base branch {self.base_name}")
                for a in applied:
                    self.result(a["e"][0], f"queue: the batch with {a['e'][1]} was shipped, but it is not on the remote base branch {self.base_name}", notify=False)
                return "not on main"
            if head is False:               # default: tell, go on (ship exit 0 is the contract); a merge may still be on its way / 알리기만 하고 이어 간다
                note = f"queue: {rel} was shipped, but its tip is not seen on {self.base_name} yet (main_check = \"block\" would hold the batch; false turns this off)"
                self.tell_leads(note)
                st = self.state()
                st.setdefault("unseen", {})[rel] = {"tip": tip, "at": int(time.time())}
                self.save_state(st)
                head = None
        else:
            head = None
        self.cleanup_branches(branches_out)
        build = rel
        if self.cfg.get("ready"):
            self.stage("ready")
            end = time.time() + int(self.cfg.get("ready_timeout", 1200))
            while True:
                rc, out = self.sh(self.cfg["ready"], self.tip, 120, env)
                if rc == 0:
                    build = out.strip().splitlines()[-1].strip() if out.strip() else rel
                    break
                if time.time() > end:
                    self.deploy(lane, rel, "deploy", "fail", detail="the build did not come up in time")
                    return "not ready"
                self.beat()
                time.sleep(int(self.cfg.get("ready_every", 15)))
        self.deploy(lane, rel, "deploy", "done")
        self.deploy(lane, rel, "verify", "run")
        self.stage("verify")
        fails = 0
        env.update({"BUILD": build})
        for a in applied:
            for c in a["checks"]:
                rc, out = self.sh(c, self.tip, int(self.cfg.get("check_timeout", 900)), env)
                if rc:
                    fails += 1
                    msg = f"queue: build {build}: the check of {a['e'][1]} failed ({c}): …{out.strip()[-240:]}"
                    self.result(a["e"][0], msg)
                    for r in self.cfg.get("qa", []):
                        self.result(r, msg)
        self.deploy(lane, rel, "verify", "fail" if fails else "done")
        summary = f"queue: build {build} is live: " + "; ".join(f"{a['subject']} ({a['e'][0]})" for a in applied) + (f". {fails} check(s) failed." if fails else ". Its checks passed.")
        for r in self.cfg.get("qa", []):
            self.result(r, summary)
        if head:
            text = f"On {self.base_name}: {head} has {', '.join(a['subject'] for a in applied)[:300]} (checked on the remote)"
            for r in dict.fromkeys(([self.cfg["lead"]] if self.cfg.get("lead") else []) + list(self.cfg.get("qa", []))):
                self.result(r, text)
        for a in applied:
            self.put_away(a["e"], "done")
        st = self.state()
        st.update({"shipped": tip, "build": build, "at": int(time.time())})
        st.pop("ship_failed", None)
        self.save_state(st)
        return "shipped " + build

    # ── batching ──
    def batch_cfg(self):
        """(N pieces, T seconds) or None when batching is off / 묶음 (조각 수, 초). 꺼져 있으면 None"""
        try:
            n = int(self.cfg.get("batch") or 0)
            t = int(float(self.cfg.get("every") or 0) * 60)
        except (TypeError, ValueError):
            return None
        return (n, t) if n > 0 else None

    def next_ship(self, entries):
        """When the time limit is up: T after the last ship started, else after the oldest piece came / 시간 한도가 차는 때"""
        b = self.batch_cfg()
        if not b or not b[1]:
            return None
        last = self.state().get("last_start")
        if not last and entries:
            last = min(os.path.getmtime(e[3]) for e in entries)
        return int(last + b[1]) if last else None

    def gate(self, entries):
        """"" to go on, else why it waits. Ships at N pieces, or T after the last ship started, whichever first; one
        `ship-now` goes round it once / 빈 문자열이면 진행. N 개가 쌓이거나 마지막 배포 시작 T 뒤, 먼저 오는 쪽"""
        b = self.batch_cfg()
        if not b or self.state().get("ship_now"):
            return ""
        due = self.next_ship(entries)
        if len(entries) >= b[0] or (due is not None and time.time() >= due):
            return ""
        return f"batching {len(entries)}/{b[0]}"

    def ship_now(self):
        st = self.state()
        st["ship_now"] = int(time.time())
        self.save_state(st)

    # ── branches ──
    def kept_branches(self):
        """Names that are never deleted: keep_branches, the repo's default branch, the host's protected ones.
        None when the default branch cannot be told: then nothing is deleted / 지우지 않는 이름. 기본 브랜치를 모르면 None"""
        keep = set(self.cfg.get("keep_branches") or [])
        rc, out = git(self.folder, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
        if rc == 0 and out.startswith("origin/"):
            keep.add(out[len("origin/"):])
        else:
            rc, out = git(self.folder, "ls-remote", "--symref", "origin", "HEAD")
            m = re.search(r"ref: refs/heads/(\S+)\s+HEAD", out) if rc == 0 else None
            if not m:
                return None
            keep.add(m.group(1))
        if shutil.which("gh"):
            rc, out = self.sh("gh api 'repos/{owner}/{repo}/branches?protected=true' --paginate --jq '.[].name'", self.folder, 30)
            if rc == 0:
                keep.update(x.strip() for x in out.splitlines() if x.strip())
        return keep

    def delete_branches(self, names):
        """Delete these branches on the remote, except the kept ones (and, with branch_prefix, only those that start with
        it). Returns (deleted, refused) / 원격에서 지운다. 지키는 브랜치는 빼고. (지운 것, 거절한 것)"""
        keep = self.kept_branches()
        prefix = self.cfg.get("branch_prefix") or ""
        done, refused = [], []
        for n in names:
            if keep is None or n in keep or not n or (prefix and not n.startswith(prefix)):
                refused.append(n)
                continue
            rc, out = git(self.folder, "push", "origin", "--delete", n)
            (done if rc == 0 else refused).append(n)
        return done, refused

    def cleanup_branches(self, path):
        try:
            names = [x.strip() for x in open(path).read().splitlines() if x.strip()]
        except OSError:
            return
        done, refused = self.delete_branches(names)
        self.logf(f"queue: deleted branches {done}, kept {refused}")

    def status_line(self):
        st = self.state()
        n = len(self.pending())
        rej = len(self.open_rejects())
        line = f"queued {n}, rejected {rej}, last build {st.get('build', '-')}" + (", last ship FAILED" if st.get("ship_failed") else "")
        if st.get("gate_failed"):
            line += f", held: {st['gate_failed'].get('why', '')[:80]}"
        b = self.batch_cfg()
        if b:
            nxt = self.next_ship(self.pending())
            line += f" · batching {n}/{b[0]}" + (f" · next ship {time.strftime('%H:%M', time.localtime(nxt))}" if nxt else "")
        return line
