# Remote seam: what public hivemux gives the private Remote add-on

Contract between core (this repo, MIT) and the paid Remote add-on (private repo `hivemux-remote`). Core holds only these seams; relay,
connector, pairing, crypto and the app shell are not here. Design: `docs/pages/remote-design.html`. Remote's proposal: `hivemux-remote/docs/seam-needs.md`
(05dd8f7); the numbers in brackets (R1..R15) are its asks. Status: **contract, not built**. Each section says who builds what and the check that ends it.

Words: *connector* = the Mac program of the add-on; *shell* = the app page at app.hivemux.dev; *page* = `share/office/team.html`.

## 0. Rules that hold everywhere

- A project is always named. There is no fallback to a pane or cwd team on any seam call (the connector has no `TMUX_PANE`; `hivemux-office` drops it at start).
  Unknown name = `{"ok":false,"say":"No such project"}`, exit 1. Same rule as M4: an explicit name, never a guess.
- Core never opens a port for this. The connector spawns `hivemux-office --team-api ...` as the same user; trust is the connector's allow-list plus the per-project switch (§5).
- Nothing in core names the add-on's relay, keys or accounts. Core knows only: the `remote` command (§6), the `--remote` flag (§1), the extra `post` fields (§3), `lead/message` (§4), the page seam (§2).
- Screen text is in the person's language (`tr()`), records in English. `say` carries no path.

## 1. Read calls (stage 1)

`hivemux-office --team-api [--remote] <kind> ...` prints one JSON object, exit 0 (error: `{"ok":false,"say":"..."}`, exit 1). Kinds today:
`state <name|"">`, `answers <name|""> [1]`, `report <name> [date]`, `prompt <name> <role>`, `file <name> <path>`, `post <action> '<json>'`.
New in core: `turns` (§7).

`--remote` (R1), placed right after `--team-api`, plus `--only a,b` (the enabled list; empty list = nothing):

| Field | With `--remote` |
|---|---|
| `projects[]` | only names in `--only`; `folder` removed; `marks` removed |
| `project` (detail) | absolute paths turned into project-relative ones or removed; `ssh`, connected-Mac data, `nav` removed |
| `templates`, `lang` | kept |
| `answers ""` | only `--only` projects |
| any call for a project not in `--only` | `{"ok":false,"say":"No such project"}`; the name is not confirmed to exist |
| `file` | `ok:false` when the path leaves the project folder or is a link out of it (as the preview does); size is the connector's cap |

Scrub is by field in one core function (`remote_scrub`); free text written by teammates is **not** rewritten (core cannot know what a note means).
The connector keeps its own deny-list (a string equal to a non-enabled project name drops the frame); that is the second line, not the first.

Without an office server (R2): `--team-api` needs only tmux and the team files. `turn` and `ans` (my turn / answers counts) are file reads and work.
`marks` come from add-ons through the server and are `[]` without it; Remote hides extension tabs anyway (§2). With no tmux server there are no sessions, so `projects` is `[]`:
the connector shows "Mac off / last state HH:MM" from its own clock.

Stable output (R3): in `--remote` mode `state` carries `rev`, a hash of the answer **with clock-like fields removed** (relative times such as "x s ago", `now`, per-call ids).
Two calls on an unchanged team return equal bytes. The list of removed fields lives in code (`REMOTE_VOLATILE`) and a test calls `state` twice on a quiet team and compares. The connector may use `rev` to skip diffing.

Cost (R5): each call starts Python (not measured yet; remote's guess is 0.1 to 0.3 s). `--team-api --remote serve` (lines in, lines out, same kinds) is **not** built now; asked for later with a number.

## 2. The page inside the shell (R9..R12)

The shell serves the page bytes the connector reads from `share/office/team.html` (hash sent with them) in `<iframe sandbox="allow-scripts">`, no `allow-same-origin`, CSP `default-src 'none'`.

**One network function.** Every `fetch`/`EventSource` in the page goes through `hmNet(method, path, body)` (default: `fetch` to the same origin, as now). The page has no other network call; a test greps for it (check §8-a).
When the page runs in the shell (`?shell=1` or `window.name === "hm-shell"`), `hmNet` posts instead and the page does not call `/heartbeat` or `/projects`. In shell mode the page takes `hm-res` and `hm-init` only when `event.source === window.parent`; a message from any other window is ignored. (The local page keeps `frame-ancestors 'none'`.)

```
page  -> shell : {t:"hm-req", id, method, path, body}          id: page-unique string
shell -> page  : {t:"hm-res", id, ok, status, json | text}
shell -> page  : {t:"hm-init", lang, w, h, touch}               once after load
page  -> shell : {t:"hm-open", url}                             a link: the shell decides, the page never navigates
```

Paths the page uses (unchanged from today): GET `/team/state`, `/team/report`, `/team/honey`, `/team/answers`, `/team/prompt`, `/team/file`; POST `/team/<action>`. In the shell, GET `/team/state` is answered from the shell's mirror. A `/team/file` answer is json `{ok, b64, ctype}` (the page reads `r.json()`; `hmNet` has no separate b64 field).
Extra path `/caps` (shell only): answers `{"actions":[...]}`, the allow-list of §4 for this project. The page shows only what `/caps` lists, hides the extension tabs (Swarm, Autopilot), and hides "open on Mac", disband, role edit, assist.
Without `/caps` (local page) nothing is hidden; local behaviour does not change.

Opaque origin: `localStorage`, `sessionStorage` and cookies are used through one wrapper that falls back to memory on error; no `window.open`, no top navigation, no external font, image or script. Links go through `hm-open`.
Layout: 390 px (tabs at the bottom: My turn, Board, Answers, Team; sheet for detail; 44 px targets; no hover-only action) and 820 px (list left, detail right). Wide tables scroll inside their box. Local narrow windows get the same layout.

## 3. Extra fields on `post` (R6..R8)

`post <action> '<json>'` accepts, besides today's fields:

- `via: "remote"` and `dev: "<device label>"` (label is cut at 40 characters). Core writes one ledger line per accepted or refused post carrying `via` to `<team>/.hivemux/remote.log`
  (`epoch TAB dev TAB action TAB project TAB ok`; moved by year like the other ledgers) and the page shows "answered from phone 14:02" from it. `via: "remote-voice"` (voice input on the phone) is accepted exactly like `"remote"`: same allow-list, same `rid` rules, one ledger line that carries a sixth column `voice`; any other `via` is ignored and leaves no ledger line, but a post that carries `rid` or `dev` with such a `via`, or with none, is refused (`Unknown via`) and acts on nothing. `--team-api --remote caps` (no `--only`) answers `{"ok":true,"vias":["remote","remote-voice"]}`: exactly the vias this core logs; an older core fails on `caps`, so the add-on sends no newer `via` to it.
- `rid: "<string up to 64>"` (R7). The first result for a `rid` is kept 24 h in `<team>/.hivemux/remote-rid.json`; the same `rid` again returns that result and does nothing. Actions are therefore safe to retry; without `rid` they behave as today.
- G2 (remote's review): the kept result is keyed by `(action, project, rid)` with a hash of the rest of the body. The same `rid` with another action, project or body answers `{"ok":false,"say":"rid-reused"}` and does nothing; the earlier result is never returned for it. Under `flock` held across the action, so two posts with one `rid` never both act.
- G1: under `--remote`, `post` takes `--only` like every call. The `project` field is required (never taken from the cwd, a pane or another field); a missing, empty, unknown or not enabled project all answer `{"ok":false,"say":"No such project"}`. A refused post that carries `via` is logged too (ok 0).
- `dev` is cut at 40 characters and stripped of control, bidi and zero-width characters in core (the connector does the same first).
- Failure shape stays `{"ok":false,"say":"..."}`; in `--remote` mode `say` has no paths (scrubbed with the same function as §1).

Both sides hold the allow-list (§4). Under `--remote`, core refuses any `post` action not on it (allow-list, not deny-list: a new verb is closed by default): `{"ok":false,"say":"..."}`, nothing changed. Without `--remote` core refuses what the page's own `team_post` refuses today, plus the project rules of §0.

In the page, `dev` and `via` (and every field of `remote.log`) are rendered as text, never as markup. `remote-rid.json` and `remote.log` are written under `flock`.

## 4. Verbs

Stage 2 allow-list (connector side; written here so both sides agree): `question/answer`, `question/done`, `reply/ask`, `reply/done`, `reply/seen`, `reply/new`, `reply/reopen`, `watch/stop`, `deploy/close`, `notify`, `lead/message`.
Never in the first version: `disband`, `role/delete`, `role/add`, `role`, `mode`, `goal`, `trust`, `diet`, `assist*`, `use`, `rename`, `order`, `up`, `down`, `pages`, `orphans/close`, `summary`, `save`, `file/open`, `question/wake`, `question/refresh`.

`lead/message` is built by core: `post lead/message '{"project":"p","text":"..."}'`, text 1..2000 characters; optional `"to":"<thread id>"` adds to that thread of the same project (unknown id: a new thread). It returns `{"id":"m<message id>","thread":"r<thread id>","queued":bool}`: the thread (`replies.json`, shown by `turns`/Chat) is opened first with the user's entry (`via:"phone"`; the thread id rides in the message file, so a turn that ends at once still lands), and the lead's answer to the turn it starts is appended by the Stop hook, no text rule. Control characters are stripped (newline kept) and the text cut at 2000 before it is sent or typed; ESC, `\r` and tmux key names arrive literally.
- It is `hivemux team send lead "<text>"` with the sender `user/phone`, kind action, marked "sent from phone" in the lead's view and in the board's handoffs.
- Delivery is the inbox's: it is typed only when the lead is resting; a working lead gets it when it rests. It never types into a working or drafting input. Result: `{"ok":true,"id":"m...","queued":true|false}` (`queued` = it waits for the lead to rest).
- It goes to the lead of the named project only (M4 rules, no pane fallback). A project with no lead role: `{"ok":false,"say":"..."}`.
- Core builds it and its two-team test (§8-d) before the connector may list it.

## 5. Per-project switch (R: remote's §2)

Owned by the add-on (`<state dir>/enabled.json`, `hivemux remote project on|off|list <name>`); default off. Core gives the connector the list as `--only` on every call; core keeps no copy.
A menu entry "Remote: on/off" in the page's project menu may run that command later; it needs nothing new from core.

## 6. Entry and Guard (R13..R15)

Found while writing this: `bin/hivemux-remote` already exists in core (the tmux key `prefix R`: a Claude Remote Control window). `bin/hivemux`'s extension lookup skips any name that also exists in `$HM_BIN`,
so an add-on called `hivemux-remote` would never be reached by `hivemux remote`. Decision proposed here (lead to confirm):

- The add-on binary is **`hivemux-remote-team`** (name for the extension mechanism: `remote-team`).
- Core adds in `bin/hivemux`: `remote) shift; ... exec` that add-on with `HIVEMUX_BIN=<core bin>`, `HX_OFFICE=<bin/hivemux-office>`, `HX_BIN=<bin/hivemux, absolute>`, `HX_STATE=~/.local/share/hivemux/remote`; without it, one line to stderr: `Remote is a paid add-on: https://hivemux.dev` (exit 64, the line in the person's language; HQ's Keeper place reads 64 as "not installed"; the add-on's own stdout and exit code pass through untouched, `--json` included). `hivemux remote` never starts anything else.
- Subcommands belong to the add-on: `pair`, `devices`, `revoke`, `on`, `off`, `project`, `run`, `status`.
- The Guard is the existing extension hook: `hivemux extensions-start` runs `hivemux-remote-team background` whenever the tmux server loads its settings (it must do nothing when already running). `hivemux remote on` may also add a launchd agent
  for a Mac with no tmux server; core has no launchd helper for this and does not need one. `remote off` removes it. (R14: this is the answer; no core launchd code.)
- State dir (R15): `~/.local/share/hivemux/remote/`. `hivemux doctor` and `hivemux uninstall` leave it alone (uninstall says so in one line); a test lists the paths core removes.

## 7. Push (stage 2/3, planning)

`--team-api --remote turns` prints `{"<name>":{"turn":n,"ans":n}}` for the `--only` projects: only file reads (`open_questions`, `open_replies`), no tmux writes, no log lines, no server needed. Cheap to poll every 30 s. Built (`remote_api`, kind `turns`).

## 8. What ends stage 0 (checks, scripted)

a. Network calls in `team.html` outside `hmNet`: 0 (grep test, also `EventSource`, `sendBeacon`, `XMLHttpRequest`, `/heartbeat` reached only when not in the shell).
b. `shell=1` run (a message from another window is ignored; `hm-res`/`hm-init` only from `window.parent`) (headless, fake shell answering `hm-req`) loads `state`, switches tabs, answers a question; with no `localStorage` and a sandboxed origin: 0 console errors.
c. 390 px: horizontal scroll 0 on every tab; 820 px: two columns; touch targets >= 44 px on the 390 page.
d. `lead/message`: text with ESC, `\r` and tmux key names arrives literally; working lead -> `queued:true`, nothing typed; resting lead -> delivered once; project A named from a pane of team B -> goes to A only; unknown or empty project -> error, nothing sent.
e. `--team-api --remote`: no `folder`, `ssh`, `nav`, other project name or absolute path in the scrubbed fields and in `say` of `state`, `answers`, `report`, `file` for a team with a second project (free text such as a note title is not rewritten, §1); two `state` calls on a quiet team are equal. `file '../x'` and a link out of the project -> `ok:false`.
f. `post` with `via`/`dev`/`rid`: record line written; same `rid` twice acts once; unknown `via` ignored; `--remote post disband|role/delete` -> `ok:false`, nothing changed; `dev='<img src=x onerror=...>'` shows as text in the page.
g. `hivemux remote` without the add-on prints the one line; with a fake add-on gets the three env variables. All earlier tests stay green.

## 9. Order

1. This document, reviewed by lead and remote (nothing else changes).
2. Core seams in this order: `hmNet` + `/caps` + opaque-origin storage wrapper; 390/820 layout; `--remote`/`--only`/`rev`; `lead/message`; `post` fields; `hivemux remote` entry; `turns`.
3. Each step merged with its check from §8 and the full suite green; the hash goes to lead first.

## 10. Added after remote's review (G3..G5)

- G3: `hivemux-office --team-api page` (also under `--remote`) answers `{"ok":true,"b64":"...","sha256":"..."}`: the bytes of `share/office/team.html` the local server serves for `/team`. The connector never guesses the install layout (brew or checkout).
- G4: `file <project> <path> --max-bytes N`: a file larger than N answers `{"ok":false,"say":"too-big"}` before anything is read or encoded; the size is taken from the same opened file the bytes are read from.
- G5: with `--remote`, `state ""` lists only the enabled names. The connector takes the other names from a plain `state ""` (kept in memory, never sent) to drop a frame where a string equals a not enabled name. Free text is not scrubbed (§1).
- Stage 0 (qa on 91a534c): (1) a `post` with an empty or missing `project` answers `{"ok":false,"say":"No such project"}` on every path, local too; core never takes the project from the caller's pane or folder (`report`, `prompt`, `file` with an empty project too). (2) The page from `page` carries `class="hm-shell"` on `<html>`: design.css hides the body until it is set and shell.js is left out. (3) `--team-api` exits 1 when its answer is `{"ok":false,...}`; the JSON is still on stdout, read it on exit 1 too. (4) Under `--remote`, the target of a markdown link `[label](path)` in a question or answer `body` is project-relative when the path is inside the project and empty otherwise (the label stays; the rest of free text is not rewritten).
