// usage: node picker_scroll.mjs <base-url> [project] [extra page paths...]   (needs Google Chrome; no npm packages)
// The sidebar project picker, opened on a long list (40 projects, some waiting for the person, so the shown order differs
// from the option order): the highlight starts on the current project and it is inside the list's viewport (centered when
// there is room); arrow keys move from it; after a typed filter is cleared it is back on the current project.
// Pages: team, artifacts (+ any path given, e.g. /x/<extension>; the building page has no picker). Prints 'pass n · fail m' first, then the failed lines.
// Exit 0 passed, 3 not yet (no Chrome or the server does not answer), else 1.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const base = (process.argv[2] || '').replace(/\/$/, ''), proj = process.argv[3] || 'hivemux', extra = process.argv.slice(4);
const CHROME = process.env.HX_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
if (!base || !fs.existsSync(CHROME)) { console.log('not yet · no base url or no Chrome'); process.exit(3); }
try { const r = await fetch(base + '/team?project=' + encodeURIComponent(proj)); if (!r.ok) throw 0; } catch { console.log('not yet · server does not answer'); process.exit(3); }

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'hx-picker-'));
const port = 9900 + Math.floor(Math.random() * 200);
const ch = spawn(CHROME, ['--headless=new', '--remote-debugging-port=' + port, '--user-data-dir=' + dir, '--no-first-run', 'about:blank'], { stdio: 'ignore' });
const done = (code) => { try { ch.kill(); } catch {} try { fs.rmSync(dir, { recursive: true, force: true }); } catch {} process.exit(code); };
setTimeout(() => { console.log('fail · timed out'); done(1); }, 150000);

let list;
for (let i = 0; i < 40; i++) { try { list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); if (list.find((t) => t.type === 'page')) break; } catch {} await sleep(300); }
const ws = new WebSocket(list.find((t) => t.type === 'page').webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let id = 0; const pend = {};
ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pend[d.id]) { pend[d.id](d); delete pend[d.id]; } };
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pend[i] = r; ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (expr) => { const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails)); return r.result?.result?.value; };

// 40 fake projects; every 5th waits for the person (listed first), the current one is picked by the case
const SETUP = (cur) => `(() => {
  const sel = document.querySelector('select.project'); if (!sel || !globalThis.hmProject) return 'no-select';
  const ps = Array.from({ length: 40 }, (_, i) => ({ name: 'proj' + String(i).padStart(2, '0'), turn: i % 5 === 0 ? 2 : 0, marks: [], team: i % 3 === 0 }));
  sel.innerHTML = ps.map((p, i) => '<option value="' + i + '"' + hmProject.optAttrs(p) + (p.name === ${JSON.stringify(cur)} ? ' selected' : '') + '>' + p.name + '</option>').join('');
  document.querySelector('.hm-dd-btn').click();
  return document.querySelector('.hm-dd-pop') ? 'ok' : 'no-pop';
})()`;
const STATE = `(() => {
  const pop = document.querySelector('.hm-dd-pop'); if (!pop) return null;
  const L = pop.querySelector('.hm-dd-list'), hot = [...L.querySelectorAll('.hm-dd-opt.hot')], on = L.querySelector('.hm-dd-opt.on'), lr = L.getBoundingClientRect();
  const h = hot[0], hr = h ? h.getBoundingClientRect() : null;
  return { hots: hot.length, hot: h ? h.querySelector('.hm-dd-name').textContent : null, on: on ? on.querySelector('.hm-dd-name').textContent : null,
    inView: !!hr && hr.top >= lr.top - 1 && hr.bottom <= lr.bottom + 1, offset: hr ? Math.round((hr.top + hr.bottom) / 2 - (lr.top + lr.bottom) / 2) : null,
    row: hr ? hr.height : 0, atEdge: L.scrollTop <= 1 || L.scrollTop + L.clientHeight >= L.scrollHeight - 1,
    next: h && h.nextElementSibling && h.nextElementSibling.classList.contains('hm-dd-opt') ? h.nextElementSibling.querySelector('.hm-dd-name').textContent : null,
    prev: h && h.previousElementSibling && h.previousElementSibling.classList.contains('hm-dd-opt') ? h.previousElementSibling.querySelector('.hm-dd-name').textContent : null };
})()`;
const KEY = (k) => `document.querySelector('.hm-dd-q').dispatchEvent(new KeyboardEvent('keydown',{key:'${k}',bubbles:true}))`;
const TYPE = (v) => `(() => { const q = document.querySelector('.hm-dd-q'); q.value = ${JSON.stringify(v)}; q.dispatchEvent(new Event('input', { bubbles: true })); })()`;

let pass = 0, fail = 0; const bad = [];
const check = (name, ok, why) => { if (ok) pass++; else { fail++; bad.push(`FAIL ${name}: ${why}`); } };
const pages = [['team', '/team?project=' + encodeURIComponent(proj)], ['artifacts', '/artifacts?project=' + encodeURIComponent(proj)], ...extra.map((p) => [p, p])];
await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
for (const [pn, url] of pages) {
  await send('Page.navigate', { url: base + url });
  let ready = false;
  for (let i = 0; i < 50 && !ready; i++) { await sleep(300); ready = await ev(`!!document.querySelector('select.project') && !!document.querySelector('.hm-dd-btn') && !!globalThis.hmProject`).catch(() => false); }
  if (!ready) { console.log('not yet · no picker on ' + pn); done(3); }
  await sleep(1500);
  // near the end (a waiting project is listed first, so the option order and the shown order differ), near the start, the middle
  for (const cur of ['proj37', 'proj01', 'proj20', 'proj35']) {
    await ev(`document.querySelector('.hm-dd-pop') && document.querySelector('.hm-dd-btn').click()`);
    const r = await ev(SETUP(cur)); if (r !== 'ok') { console.log('not yet · ' + pn + ' ' + r); done(3); }
    const nm = `${pn} ${cur}`;
    let s = await ev(STATE);
    check(nm + ' one highlight', s.hots === 1, `${s.hots} highlighted`);
    check(nm + ' highlight = current', s.hot === cur && s.on === cur, `highlight ${s.hot}, current row ${s.on}`);
    check(nm + ' visible', s.inView, 'highlighted row is outside the list viewport');
    check(nm + ' centered', s.atEdge || Math.abs(s.offset) <= s.row * 1.5, `${s.offset}px off the center`);
    const nx = s.next, pv = s.prev;
    if (nx) { await ev(KEY('ArrowDown')); s = await ev(STATE); check(nm + ' down', s.hot === nx && s.inView, `after down: ${s.hot}, expected ${nx}, inView ${s.inView}`); await ev(KEY('ArrowUp')); s = await ev(STATE); check(nm + ' down+up', s.hot === cur && s.inView, `after up: ${s.hot}`); }
    if (pv) { await ev(KEY('ArrowUp')); s = await ev(STATE); check(nm + ' up', s.hot === pv && s.inView, `after up: ${s.hot}, expected ${pv}`); }
    await ev(TYPE('proj3')); s = await ev(STATE);
    check(nm + ' filter: first', !!s.hot && s.hot.startsWith('proj3') && s.inView, `highlight ${s.hot}`);
    await ev(TYPE('')); s = await ev(STATE);
    check(nm + ' filter cleared', s.hot === cur && s.inView && (s.atEdge || Math.abs(s.offset) <= s.row * 1.5), `highlight ${s.hot}, inView ${s.inView}, ${s.offset}px off the center`);
    await ev(`document.querySelector('.hm-dd-q').dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))`);
  }
}
console.log(`pass ${pass} · fail ${fail}`);
for (const b of bad) console.log(b);
done(fail ? 1 : 0);
