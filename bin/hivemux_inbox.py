"""A role's inbox: a message is a file before it is anything else, so it cannot be lost, only late.
hivemux types it into the role's prompt when the role rests, and counts it delivered once the role's prompt hook sees
the id come back as a turn (the "[m<id>]" at the start of the text). Not acked in time: typed again, up to a cap, then
it is reported (stuck) instead of looping. "Seen by the model" cannot be known; "became a turn" can.
Called by bin/hivemux-team (send, tell, inbox ...). No database: files, atomic rename, one lock per role.
역할의 받은편지함: 메시지는 무엇보다 먼저 파일이라 잃지 않고 늦을 뿐이다. 역할이 쉴 때 입력창에 쳐 넣고, 역할의 프롬프트 훅이
글 앞의 "[m<id>]" 를 턴으로 보면 전달된 것으로 센다. 제때 확인이 안 되면 다시 치고, 상한이 넘으면 되풀이하지 않고 알린다.

.hivemux/inbox/<role>/<id>.msg   header (from, kind, at, not_before), "---", body. kind: action (delivered) | fyi (rides on the next action)
                    <id>.sent    {"at", "tries", "with": [fyi ids]}     <id>.acked    {"at"}     <id>.stuck
                    <id>.withdrawn  the sender took it back: never delivered     not_before: held until that time (send --at)
                    <id>.closed  the role's turn ended with Done:/Blocked:/Queued:     <id>.woken  the open work was followed up once
"""
import contextlib, fcntl, json, os, re, subprocess, time

ID_RE = re.compile(r"^\s*\[m([0-9a-z]{6,12})\]")
REST_GRACE = 20      # seconds a role rests with a typed message not acked before it is typed again
INLINE = 300          # a one-line body up to this many characters goes in the text, else a pointer to the file / 이보다 길면 파일 포인터


# queue notices that need an answer from the role: a patch sent back / 역할이 답해야 하는 줄 알림
# anchored after "queue: <task> ", with a "(for <role>: …)" prefix allowed: a subject that merely says "was rejected" is not one
QUEUE_TASK = re.compile(r"^(?:\(for [^)]*\)\s*)?queue: (?:shipping the batch with )?(\S+)")
REJECT_RE = re.compile(r"^(?:\(for [^)]*\)\s*)?queue: (?:shipping the batch with )?\S+ (?:was rejected|was pulled from the batch|failed on a file it changed|could not be committed)")


def task_name(t):
    """A queue task's exact name as a notice or a closing line writes it (trailing punctuation off): no stem, no suffix guess;
    pieces are linked only by the explicit --resends of the queue / 이름 그대로 (꼬리 구두점만 뗀다). 이어짐은 --resends 만"""
    return t.rstrip(".,;:)")
WAKES = 2             # an open item is followed up this many times at most


def followable(m):
    """Open work a turn's closing line settles and the follow-up chases: not hivemux's own wake notes, and from the queue only the
    ones that send a patch back / 닫는 줄이 끝내고 후속이 쫓는 일: hivemux 자신의 알림은 아니고, 줄에서는 돌려보낸 것만"""
    return m["from"] != "hivemux" and (m["from"] != "queue" or bool(REJECT_RE.match(m["body"])))


def _write(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def _read(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


class Inbox:
    def __init__(self, folder, ack_after=120, max_tries=4):
        self.root = os.path.join(folder, ".hivemux", "inbox")
        self.ack_after, self.max_tries = ack_after, max_tries

    def dir(self, role):
        d = os.path.join(self.root, role)
        os.makedirs(d, exist_ok=True)
        return d

    def path(self, role, mid, ext):
        return os.path.join(self.dir(role), f"{mid}.{ext}")

    # ── send ──
    def send(self, to, frm, body, kind="action", at=0, thread=""):
        if not re.fullmatch(r"[A-Za-z0-9._-]+", to):
            raise ValueError("role: letters, digits, . _ -")
        if kind not in ("action", "fyi"):
            raise ValueError("kind: action or fyi")
        mid = format(int(time.time() * 1000), "x")          # sorts by time / 시간순
        while os.path.exists(self.path(to, mid, "msg")):
            mid = format(int(mid, 16) + 1, "x")
        _write(self.path(to, mid, "msg"), f"from: {frm}\nkind: {kind}\nat: {int(time.time())}\n" + (f"thread: {thread}\n" if thread else "") + (f"not_before: {int(at)}\n" if at else "") + f"---\n{body.strip()}\n")
        return mid

    def _commits(self, body):
        """(commits a text names by hash, number of hash-like words that do not resolve here)"""
        out, miss, t0 = [], 0, time.time()
        for h in re.findall(r"(?<![0-9A-Za-z])[0-9a-f]{7,40}(?![0-9A-Za-z])", body)[:20]:     # at most 20 words, 2 s
            if time.time() - t0 > 2:
                return [], 1
            try:
                r = subprocess.run(["git", "-C", os.path.dirname(os.path.dirname(self.root)), "rev-parse", "--verify", "-q", h + "^{commit}"],
                                   capture_output=True, text=True, timeout=10)
            except (OSError, subprocess.SubprocessError):
                return [], 1
            if r.returncode != 0:
                miss += 1
            elif r.stdout.strip() not in out:
                out.append(r.stdout.strip())
        return out, miss

    def _ancestor(self, old, new):
        try:
            return subprocess.run(["git", "-C", os.path.dirname(os.path.dirname(self.root)), "merge-base", "--is-ancestor", old, new],
                                  capture_output=True, timeout=10).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def older_check_hints(self, role, frm, mid, limit=20, budget=2.0):
        """Ids of older open actions from the same sender that name only commits older than the ones message `mid` names: a hint
        for --replaces, nothing is closed. At most `limit` older messages, `budget` seconds / 닫지 않고 알리기만 한다"""
        new = self.message(role, mid)
        newc = self._commits(new["body"])[0] if new else []
        if not newc:
            return []
        t0, out = time.time(), []
        for i in [x for x in self.ids(role) if x < mid][-limit:]:
            if time.time() - t0 > budget:
                break
            m = self.message(role, i)
            if not m or m["kind"] != "action" or m["from"] != frm or os.path.exists(self.path(role, i, "closed")) or self.state(role, i) in ("withdrawn", "stuck"):
                continue
            oldc, miss = self._commits(m["body"])
            if oldc and not miss and not any(o in newc or not any(self._ancestor(o, c) for c in newc) for o in oldc):
                out.append(i)
        return out

    def replaceable(self, frm, ids):
        """[(role, id)] for the given ids, or ValueError naming the first that is not a message of this inbox from `frm`"""
        out = []
        for x in ids:
            hit = self.find(x)
            m = self.message(*hit) if hit else None
            if not m or m["from"] != frm:
                raise ValueError(x)
            out.append(hit)
        return out

    def replace(self, hits):
        """Settle exactly these (role, id): not typed yet is withdrawn, typed or open is closed. [(role, id, how)]"""
        out = []
        for r, i in hits:
            how = "closed"
            if self.state(r, i) == "new":
                how = self.withdraw(r, i)
            if how != "withdrawn":
                _write(self.path(r, i, "closed"), json.dumps({"at": int(time.time())}))
                how = "closed"
            out.append((r, i, how))
        return out

    def replied(self, to, frm, since):
        """Has `frm` sent `to` any message at or after `since` (seconds)? / frm 이 to 에게 그 뒤로 보낸 것이 있나"""
        for i in self.ids(to):
            try:
                if int(i, 16) < int(since) * 1000:         # ids are send times in ms / 아이디는 보낸 시각(ms)
                    continue
            except ValueError:
                pass
            m = self.message(to, i)
            if m and m["from"] == frm and m["at"] >= since:
                return True
        return False

    def message(self, role, mid):
        try:
            head, _, body = open(self.path(role, mid, "msg")).read().partition("\n---\n")
        except OSError:
            return None
        h = dict(l.split(": ", 1) for l in head.splitlines() if ": " in l)
        return {"id": mid, "from": h.get("from", "?"), "kind": h.get("kind", "action"), "at": int(h.get("at", 0) or 0),
                "not_before": int(h.get("not_before", 0) or 0), "thread": h.get("thread", ""), "body": body.strip()}

    def ids(self, role):
        return sorted(n[:-4] for n in os.listdir(self.dir(role)) if n.endswith(".msg"))

    def state(self, role, mid):
        if os.path.exists(self.path(role, mid, "acked")):
            return "acked"
        if os.path.exists(self.path(role, mid, "withdrawn")):
            return "withdrawn"
        if os.path.exists(self.path(role, mid, "stuck")):
            return "stuck"
        return "sent" if os.path.exists(self.path(role, mid, "sent")) else "new"

    def waiting(self, role, kind="action", now=None):
        """Messages to deliver: not acked, not withdrawn, not held for later / 전달할 것: 확인 전, 거두지 않음, 시각을 기다리지 않음"""
        out = []
        now = now or time.time()
        for i in self.ids(role):
            m = self.message(role, i)
            if m and m["kind"] == kind and self.state(role, i) in ("new", "sent") and m["not_before"] <= now:
                out.append(m)
        return out

    def in_flight(self, role):
        """True while an action message is typed but not acked, or a delivery to the role is running right now (its .delivering marker; a reader never takes the lock): the role has not taken it yet
        even if its pane looks at rest / 쳤지만 아직 확인 안 됨, 또는 지금 전달 중: 창이 쉬는 듯 보여도 역할은 아직 안 받았다"""
        if any(os.path.exists(self.path(role, m["id"], "sent")) for m in self.waiting(role)):
            return True
        try:
            pid = int(open(os.path.join(self.dir(role), ".delivering")).read().strip())
            os.kill(pid, 0)                               # a marker left by a dead process is no delivery
            return True
        except (OSError, ValueError):
            return False

    def promote_fyi(self, role, frm):
        """Undelivered fyi messages from `frm` become one action turn, once: only the newest is promoted, the older ones ride on it
        ("also read") and it is not followable. Done under the role's delivery lock, and a fyi already riding on a typed carrier is left.
        Returns the promoted ids / 안 간 fyi 중 가장 새 것 하나만 일로 바꾸고 나머지는 거기 실려 간다 (후속 안 쫓음)"""
        os.makedirs(self.dir(role), exist_ok=True)
        with open(os.path.join(self.dir(role), ".lock"), "a") as lk:
            try:
                fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return []                                 # being delivered right now: the next tick
            riding = set()
            for i in self.ids(role):
                if self.state(role, i) == "sent":
                    riding |= set((_read(self.path(role, i, "sent"), {}) or {}).get("with", []))
            mine = [m for m in self.waiting(role, "fyi") if m["from"] == frm and m["id"] not in riding]
            if not mine:
                return []
            m = max(mine, key=lambda x: (x["at"], x["id"]))
            path = self.path(role, m["id"], "msg")
            try:
                txt = open(path).read()
                _write(self.path(role, m["id"], "quiet"), "")
                _write(path, txt.replace("\nkind: fyi\n", "\nkind: action\n", 1))
            except OSError:
                return []
            return [m["id"]]

    def held(self, role):
        """Action messages kept for a later time (send --at) / 나중 시각까지 붙들어 둔 메시지"""
        now = time.time()
        return [m for m in (self.message(role, i) for i in self.ids(role))
                if m and m["kind"] == "action" and m["not_before"] > now and self.state(role, m["id"]) in ("new", "sent")]

    def withdraw(self, role, mid):
        """'withdrawn' | 'delivered' (the role already took it as a turn: too late) | 'none' / 거둔다. 이미 턴이 됐으면 늦었다"""
        if not os.path.exists(self.path(role, mid, "msg")):
            return "none"
        # under the role's delivery lock: deliver() lists and types inside it, so a message is either not yet listed (withdrawn
        # for good) or already typed (too late), never both / 역할의 배달 잠금 안에서: 배달은 잠금 안에서 고르고 치니 거두기는 그 앞이나 뒤
        os.makedirs(self.dir(role), exist_ok=True)
        with open(os.path.join(self.dir(role), ".lock"), "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            if self.state(role, mid) == "acked" or os.path.exists(self.path(role, mid, "sent")):
                return "delivered"
            _write(self.path(role, mid, "withdrawn"), json.dumps({"at": int(time.time())}))
        return "withdrawn"

    def find(self, mid):
        """(role, id) of the message whose id is `mid` or starts with it, else None / 아이디(앞부분)로 찾는다"""
        mid = mid.lstrip("m")
        for r in self.roles():
            for i in self.ids(r):
                if i == mid or (len(mid) >= 6 and i.startswith(mid)):
                    return r, i
        return None

    # ── open work: an action taken as a turn stays open until the role's turn ends with Done:/Blocked:/Queued: ──
    def open_items(self, role, skip_from=(), with_spent=False):
        out = []
        for i in self.ids(role):
            m = self.message(role, i)
            a = _read(self.path(role, i, "acked"))
            if (m and a and a.get("open") and m["kind"] == "action" and m["from"] not in skip_from and not a.get("via")
                    and not os.path.exists(self.path(role, i, "closed")) and (with_spent or not self.spent(role, i))):
                out.append({**m, "acked_at": int(a.get("at", 0))})
        return out

    def needs_runner(self, lead=""):
        """Some role has work a runner has to carry on: messages waiting or held, or open work (acked, no closing line) to follow up.
        The lead's open work goes to the digest, never a wake
        어느 역할이든 러너가 이어 갈 일이 있다: 기다리는 것, 붙들린 것, 열린 일 (리드의 열린 일은 요약으로만)"""
        for r in self.roles():
            if self.waiting(r) or self.held(r):
                return True
            if r != lead and any(followable(m) for m in self.open_items(r)):
                return True
        return False

    def spent(self, role, mid):
        """Followed up and not asked again: once it was woken it waits for the role's next turn without a closing line to arm it
        again, and after WAKES wakes never / 깨운 뒤에는 닫는 줄 없는 다음 턴이 다시 켜기 전까지, WAKES 번 뒤에는 영영 쉰다"""
        w = _read(self.path(role, mid, "woken"))
        return bool(w) and (w.get("n", 1) >= WAKES or not w.get("armed"))

    @contextlib.contextmanager
    def _wlock(self, role):
        """One lock for the woken files of a role: rearm (Stop hook) and mark_woken (runner) read, change and write them / 깨움 파일 잠금"""
        with open(os.path.join(self.dir(role), ".woken.lock"), "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            yield

    def rearm(self, role):
        """A turn ended without a closing line: what was woken (and not yet WAKES times) is open again / 닫는 줄 없이 끝난 턴"""
        n = 0
        with self._wlock(role):
            for i in self.ids(role):
                w = _read(self.path(role, i, "woken"))
                if w and not w.get("armed") and w.get("n", 1) < WAKES and not os.path.exists(self.path(role, i, "closed")):
                    w["armed"] = True
                    _write(self.path(role, i, "woken"), json.dumps(w))
                    n += 1
        return n

    def close_open(self, role, upto=None, only=None):
        """The role's turn ended with a closing line: what it had taken by then is done with; `only` (ids) narrows it
        닫는 줄로 끝난 턴: 그때까지 받은 것은 끝. only 는 아이디로 좁힌다"""
        n = 0
        for m in self.open_items(role, with_spent=True):       # a woken one is settled by its own wake turn too / 깨운 것도 그 턴이 닫는다
            if (upto is None or m["acked_at"] <= upto) and (only is None or m["id"] in only):
                _write(self.path(role, m["id"], "closed"), json.dumps({"at": int(time.time())}))
                n += 1
        return n

    def close_queue_notices(self, role, task):
        """A rejected piece was re-sent or dropped: the open reject notices the queue sent the role about it are done with
        돌려보낸 조각을 다시 냈거나 버렸다: 그 일로 줄이 보낸 열린 알림은 끝"""
        task, n = task_name(task), 0
        for i in self.ids(role):
            m = self.message(role, i)
            if not m or m["kind"] != "action" or m["from"] != "queue" or not REJECT_RE.match(m["body"]):
                continue
            t = QUEUE_TASK.match(m["body"])
            if not t or task_name(t.group(1)) != task or os.path.exists(self.path(role, i, "closed")):
                continue
            st = self.state(role, i)
            if st == "new":
                self.withdraw(role, i)       # not typed yet: never typed now / 아직 안 쳤으면 치지 않는다
            elif st != "sent" and not (_read(self.path(role, i, "acked")) or {}).get("open"):
                continue                     # withdrawn, stuck or acked as not open: nothing to close
            # typed but the ack is not written yet (the role acted on it at once): closed first, so the late ack leaves it closed / 확인이 늦어도 닫힌 채
            _write(self.path(role, i, "closed"), json.dumps({"at": int(time.time())}))
            n += 1
        return n

    def mark_woken(self, role, mid):
        with self._wlock(role):
            w = _read(self.path(role, mid, "woken")) or {}
            _write(self.path(role, mid, "woken"), json.dumps({"at": int(time.time()), "n": w.get("n", 1 if w else 0) + 1}))

    def woken_n(self, role, mid):
        return int((_read(self.path(role, mid, "woken")) or {}).get("n", 1))

    # ── deliver ──
    def text_for(self, role, m, fyis=()):
        one = "\n" not in m["body"] and len(m["body"]) <= INLINE
        txt = f"[m{m['id']}] from {m['from']}: " + (m["body"] if one else f"read {self.path(role, m['id'], 'msg')}")
        if fyis:
            txt += " (also read: " + ", ".join(self.path(role, f["id"], "msg") for f in fyis) + ")"
        return txt

    def deliver(self, role, typer, now=None, resting=None):
        """Type the oldest action message that needs it; 'idle', 'waiting' (typed, ack not due), 'busy' (role not ready), 'typed'.
        One at a time per role, in order: a retry never overtakes a newer one / 한 번에 하나, 차례대로.
        resting(role) -> bool: a typed message may wait in Claude's own queue while the role works, so it is typed again
        only after the role has rested REST_GRACE seconds without acking it, never while the role is busy"""
        now = now or time.time()
        with open(os.path.join(self.dir(role), ".lock"), "a") as lk:
            try:
                fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return "busy"
            mark = os.path.join(self.dir(role), ".delivering")
            _write(mark, str(os.getpid()))
            try:
                return self._deliver_locked(role, typer, now, resting)
            finally:
                try:
                    os.unlink(mark)
                except OSError:
                    pass

    def _deliver_locked(self, role, typer, now, resting):
        riding = set()
        for i in self.ids(role):
            riding |= set((_read(self.path(role, i, "sent"), {}) or {}).get("with", []))
        for m in self.waiting(role, now=now):
            if m["id"] in riding:
                continue                                  # rides on a typed turn: its ack comes with that one
            sent = _read(self.path(role, m["id"], "sent"))
            older = []
            if not sent:                                  # unsent ones of one sender: the newest is the turn, older ride on it
                mine = [x for x in self.waiting(role, now=now) if x["from"] == m["from"] and x["id"] not in riding
                        and not os.path.exists(self.path(role, x["id"], "sent"))]
                m = max(mine, key=lambda x: (x["at"], x["id"]))
                older = [x for x in mine if x is not m and x["id"] != m["id"]]
            if sent and now - sent["at"] < self.ack_after:
                return "waiting"
            if sent and resting is not None:
                if not resting(role):
                    if sent.get("rest_since"):
                        sent.pop("rest_since")
                        _write(self.path(role, m["id"], "sent"), json.dumps(sent))
                    return "waiting"
                if not sent.get("rest_since"):
                    sent["rest_since"] = int(now)
                    _write(self.path(role, m["id"], "sent"), json.dumps(sent))
                    return "waiting"
                if now - sent["rest_since"] < REST_GRACE:
                    return "waiting"
            if sent and sent["tries"] >= self.max_tries:
                _write(self.path(role, m["id"], "stuck"), json.dumps({"at": int(now), "tries": sent["tries"]}))
                continue
            fyis = [f for f in self.waiting(role, "fyi") if f["at"] <= m["at"] and not os.path.exists(self.path(role, f["id"], "sent"))] if not sent else [self.message(role, i) for i in (sent.get("with") or [])]
            fyis = [f for f in fyis if f] + older
            if not typer(role, self.text_for(role, m, fyis)):
                return "busy"
            _write(self.path(role, m["id"], "sent"), json.dumps({"at": int(now), "tries": (sent["tries"] if sent else 0) + 1, "with": [f["id"] for f in fyis]}))
            return "typed"
        return "idle"

    # ── ack (the role's prompt hook) ──
    def ack(self, role, text, now=None):
        m = ID_RE.match(text or "")
        if not m or not os.path.exists(self.path(role, m.group(1), "msg")):
            return ""
        mid = m.group(1)
        if self.state(role, mid) != "acked":
            _write(self.path(role, mid, "acked"), json.dumps({"at": int(now or time.time()), "open": not os.path.exists(self.path(role, mid, "quiet"))}))
            for f in (_read(self.path(role, mid, "sent"), {}) or {}).get("with", []):
                if not os.path.exists(self.path(role, f, "acked")):
                    _write(self.path(role, f, "acked"), json.dumps({"at": int(now or time.time()), "via": mid}))
            try:
                os.remove(self.path(role, mid, "stuck"))
            except OSError:
                pass
        return mid

    # ── a stale copy of one of its own messages in the role's prompt box ──
    def sweep(self, role, box, idle_for, grace=60):
        """What to do about the text in an idle role's prompt box: 'enter' (its own message not acked: send it), 'clear' (acked:
        Enter would make the role read it twice), 'young' (idle less than `grace`: look again), '' (nothing of ours)
        역할 입력창에 남은 자기 메시지의 낡은 복사본: enter(확인 안 됨, 보낸다), clear(확인됨, 지운다), young(아직 일러), ''"""
        m = ID_RE.match(box or "")
        if not m or not os.path.exists(self.path(role, m.group(1), "msg")):
            return ""
        if idle_for < grace:
            return "young"
        return "clear" if self.state(role, m.group(1)) in ("acked", "withdrawn") else "enter"

    # ── look ──
    def overdue(self, role, after=600, now=None):
        """Action messages older than `after` seconds still not acked, and the stuck ones / 오래 확인 안 된 것, 걸린 것"""
        now = now or time.time()
        # only what was typed and not taken: one still waiting for a busy role was never put to it, so it is not "unconfirmed"
        # 쳐 봤는데 안 받은 것만: 바쁜 역할을 기다리는 중인 것은 아직 건넨 적이 없으니 "확인 안 됨"이 아니다
        return [m for m in self.waiting(role) if now - m["at"] > after and os.path.exists(self.path(role, m["id"], "sent"))] + [self.message(role, i) for i in self.ids(role) if self.state(role, i) == "stuck"]

    def roles(self):
        try:
            return sorted(d for d in os.listdir(self.root) if not d.startswith(".") and os.path.isdir(os.path.join(self.root, d)))
        except OSError:
            return []

    def status(self, after=600):
        out = []
        for r in self.roles():
            n, od = len(self.waiting(r)), self.overdue(r, after)
            if n or od:
                out.append(f"{r}: {n} waiting, {len(od)} overdue/stuck")
        return "\n".join(out) or "inbox empty"
