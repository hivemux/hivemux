"""Role records in SQLite (one file per team: notes/records.sqlite, WAL, FTS5), instead of ever-growing <role>-ref.md.

add / search / show / export, ingest of old ref files at a diet, and a daily backup (7 kept).
역할 기록을 SQLite 에 둔다 (팀마다 notes/records.sqlite). 늘기만 하던 <role>-ref.md 를 대신한다.
"""
import glob
import os
import re
import shutil
import sqlite3
import time

CAP = 3000          # most letters a search prints / 검색이 찍는 글자 상한
KEEP_BACKUPS = 7
# a heading with a date in it is a record; one without (important files, rules) stays in the ref file
# 날짜가 든 제목은 기록. 없는 것 (중요한 파일, 규칙) 은 ref 파일에 남는다
DATED = re.compile(r"\b(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[-/.]\d{1,2}|\d{1,2}:\d[\dx])")
KEEP_MAX = 7500     # most letters of undated sections a ref file keeps; the rest are found with `ref search` / ref 파일에 남기는 날짜 없는 절의 상한


def db_path(notes):
    return os.path.join(notes, "records.sqlite")


def connect(notes):
    os.makedirs(notes, exist_ok=True)
    c = sqlite3.connect(db_path(notes), timeout=10)
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript("""
    CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY, role TEXT NOT NULL, at TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS records_role ON records(role, id);
    CREATE TABLE IF NOT EXISTS prompts(id INTEGER PRIMARY KEY, at TEXT NOT NULL, role TEXT NOT NULL, via TEXT NOT NULL, body TEXT NOT NULL);
    CREATE VIRTUAL TABLE IF NOT EXISTS records_fts USING fts5(title, body, content='records', content_rowid='id', tokenize='unicode61');
    CREATE TRIGGER IF NOT EXISTS records_ai AFTER INSERT ON records BEGIN
      INSERT INTO records_fts(rowid, title, body) VALUES (new.id, new.title, new.body); END;
    CREATE TRIGGER IF NOT EXISTS records_ad AFTER DELETE ON records BEGIN
      INSERT INTO records_fts(records_fts, rowid, title, body) VALUES ('delete', old.id, old.title, old.body); END;
    """)
    return c


def now():
    return time.strftime("%Y-%m-%d %H:%M")


def add(notes, role, title, body, at=None):
    c = connect(notes)
    with c:
        cur = c.execute("INSERT INTO records(role, at, title, body) VALUES (?,?,?,?)", (role, at or now(), title.strip(), body))
    c.close()
    backup(notes)
    return cur.lastrowid


def add_prompt(notes, role, via, body, at=None):
    """Everything the user typed, whole (no cut, any language): append only, never pruned or rewritten.
    via: prompt (a role's window), ask (answers-tab follow-up), page (team-page answer)
    사용자가 친 모든 말을 통째로 덧붙이기만 한다 (자르지 않고, 지우지 않는다)"""
    if not str(body or "").strip():
        return 0
    c = connect(notes)
    try:
        with c:
            cur = c.execute("INSERT INTO prompts(at, role, via, body) VALUES (?,?,?,?)", (at or now(), role or "", via, str(body)))
        return cur.lastrowid
    finally:
        c.close()


def _query(q):
    # every word quoted, so punctuation in a question never breaks the FTS syntax / 단어마다 따옴표: 문장 부호가 FTS 문법을 깨지 않게
    words = re.findall(r"\w+", q, re.UNICODE)
    return " ".join('"%s"*' % w for w in words)      # prefix: Korean words carry endings / 한국어는 어미가 붙는다


def search(notes, q, role=None, n=5, cap=CAP):
    """title + date + snippet per hit, the whole output within cap letters / 결과마다 제목, 날짜, 발췌. 전체가 cap 자 이내"""
    if not os.path.exists(db_path(notes)):
        return ""
    fq = _query(q)
    if not fq:
        return ""
    c = connect(notes)
    sql = ("SELECT r.id, r.role, r.at, r.title, snippet(records_fts, 1, '[', ']', '…', 24) FROM records_fts "
           "JOIN records r ON r.id = records_fts.rowid WHERE records_fts MATCH ?")
    args = [fq]
    if role:
        sql += " AND r.role = ?"
        args.append(role)
    sql += " ORDER BY rank LIMIT ?"
    args.append(max(1, n))
    rows = c.execute(sql, args).fetchall()
    c.close()
    out = ""
    for i, r, at, t, sn in rows:
        line = f"#{i} {r} {at[:10]} {t[:80]}\n  {' '.join(sn.split())[:300]}\n"
        if len(out) + len(line) > cap:
            out += "… (more: narrow the words, or `ref show <id>`)\n"
            break
        out += line
    return out


def show(notes, rid):
    if not os.path.exists(db_path(notes)):
        return ""
    c = connect(notes)
    r = c.execute("SELECT role, at, title, body FROM records WHERE id=?", (rid,)).fetchone()
    c.close()
    return f"## {r[2]}\n({r[0]}, {r[1]})\n{r[3]}" if r else ""


def export(notes, role=None):
    """Markdown as the ref file had it: '## title' and the body as kept / ref 파일 모양: '## 제목' 과 있던 그대로의 본문"""
    if not os.path.exists(db_path(notes)):
        return ""
    c = connect(notes)
    rows = c.execute("SELECT title, body FROM records" + (" WHERE role=?" if role else "") + " ORDER BY id", (role,) if role else ()).fetchall()
    c.close()
    return "".join(f"## {t}\n{b}" for t, b in rows)


def split_sections(text):
    """(preamble, [(title, body)]): body is the text after the heading line up to the next '## ', unchanged / 제목 줄 다음부터 다음 '## ' 전까지, 그대로"""
    parts = re.split(r"(?m)^## ", text)
    sections = []
    for p in parts[1:]:
        title, _, body = p.partition("\n")
        sections.append((title.rstrip(), body))
    return parts[0], sections


def _has(c, role, title, body):
    return c.execute("SELECT 1 FROM records WHERE role=? AND title=? AND body=? LIMIT 1", (role, title, body)).fetchone() is not None


def ingest(notes):
    """Put every '## ' section of <role>-ref.md, *-old-*.md and *-archive-*.md into the database, keep the originals in
    notes/archive/, and cut each ref file to its preamble and undated sections. Safe to run again.
    Returns {"sections": found, "added": new rows, "files": [...]}
    모든 '## ' 절을 DB 에 넣고, 원본은 notes/archive/ 에 두고, ref 파일은 머리말과 날짜 없는 절만 남긴다. 다시 돌려도 안전"""
    arch = os.path.join(notes, "archive")
    files = sorted(glob.glob(os.path.join(notes, "*-ref.md")) + glob.glob(os.path.join(notes, "*-old-*.md")) + glob.glob(os.path.join(notes, "*-archive-*.md")))
    res = {"sections": 0, "added": 0, "files": []}
    if not files:
        return res
    c = connect(notes)
    before = {(r, t, b) for r, t, b in c.execute("SELECT role, title, body FROM records")}     # rows from earlier runs only / 이전 실행의 행만
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for f in files:
        base = os.path.basename(f)[:-3]
        role = re.split(r"-(?:ref|old|archive)(?:-|$)", base)[0]
        is_ref = base.endswith("-ref")
        text = open(f, encoding="utf-8").read()
        pre, secs = split_sections(text)
        if not secs:
            continue
        at = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(f)))
        os.makedirs(arch, exist_ok=True)
        shutil.copy2(f, os.path.join(arch, f"{base}.{stamp}.md"))      # the original, before anything is cut / 자르기 전 원본
        keep = []
        new = [(role, t, b) not in before for t, b in secs]
        titles = [t for t, _ in secs]
        with c:
            for (t, b), isnew in zip(secs, new):
                res["sections"] += 1
                if isnew:
                    c.execute("INSERT INTO records(role, at, title, body) VALUES (?,?,?,?)", (role, at, t, b))
                    res["added"] += 1
                # a title that comes again is a snapshot of notes, not a standing section / 되풀이되는 제목은 노트의 한 장면이다
                if is_ref and not DATED.search(t) and titles.count(t) == 1:
                    keep.append((t, b))
        if is_ref:
            kept, moved, used = "", [], len(pre) + 80 * len(keep)     # 80: a pointer line each / 가리키는 줄 몫
            for t, b in keep:
                if used + len(t) + len(b) <= KEEP_MAX:
                    kept += f"## {t}\n{b}"
                    used += len(t) + len(b)
                else:
                    moved.append(t)
            note = "".join(f"- moved to records: {t} (hivemux team ref search ...)\n" for t in moved)
            open(f, "w", encoding="utf-8").write(pre + (("\n" if pre and not pre.endswith("\n\n") else "") + note + "\n" if note else "") + kept)
        else:
            os.remove(f)             # the copy in archive/ stays / archive/ 의 사본이 남는다
        res["files"].append(base)
    c.close()
    backup(notes)
    return res


def backup(notes):
    """One copy a day in notes/archive/records-YYYYMMDD.sqlite, the newest KEEP_BACKUPS stay / 하루 한 번 복사, 최근 7개만"""
    if not os.path.exists(db_path(notes)):
        return
    arch = os.path.join(notes, "archive")
    dest = os.path.join(arch, "records-" + time.strftime("%Y%m%d") + ".sqlite")
    if os.path.exists(dest):
        return
    os.makedirs(arch, exist_ok=True)
    src = sqlite3.connect(db_path(notes), timeout=10)
    dst = sqlite3.connect(dest)
    src.backup(dst)
    dst.close()
    src.close()
    for old in sorted(glob.glob(os.path.join(arch, "records-????????.sqlite")))[:-KEEP_BACKUPS]:
        os.remove(old)


def main(notes, args, role_default=None):
    """`hivemux team ref add|search|show|export|ingest ...` for the notes folder; returns the text to print / 찍을 글을 돌려 준다"""
    import sys
    args = list(args)

    def opt(name, default=None):
        if name in args:
            i = args.index(name)
            v = args[i + 1] if i + 1 < len(args) else default
            del args[i:i + 2]
            return v
        return default
    role = opt("--role", None)
    n = int(opt("-n", "5") or 5)
    sub, args = (args[0] if args else ""), args[1:]
    if sub == "add" and len(args) >= 2:
        body = sys.stdin.read() if (len(args) < 3 or args[2] == "-") else args[2]
        if body and not body.endswith("\n"):
            body += "\n"
        return f"#{add(notes, args[0], args[1], body)}"
    if sub == "search" and args:
        return search(notes, " ".join(args), role, n) or "(no records)"
    if sub == "show" and args and args[0].isdigit():
        return show(notes, int(args[0])) or "(no such record)"
    if sub == "export":
        return export(notes, role)
    if sub == "ingest":
        r = ingest(notes)
        return f"{r['sections']} sections, {r['added']} new, files: {', '.join(r['files']) or '-'}"
    return "usage: hivemux team ref add <role> <title> [-] (body on stdin) | search <words> [--role r] [-n 5] | show <id> | export [--role r] | ingest"
