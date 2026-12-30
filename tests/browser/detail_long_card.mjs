// usage: node detail_long_card.mjs <base-url> [project]   (needs Google Chrome; no npm packages)
// My turn with a long list, a tall tray under it and a long detail (2-line heading + long body): the detail card must use its room
// and scroll to the end of its body, at 1280 and 1600 wide, also after J/K. Prints 'pass n · fail m' first, then the failed lines.
// Exit 0 passed, 3 not yet (no Chrome or the server does not answer), else 1.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const base = (process.argv[2] || '').replace(/\/$/, ''), proj = process.argv[3] || 'hivemux';
const CHROME = process.env.HX_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
if (!base || !fs.existsSync(CHROME)) { console.log('not yet · no base url or no Chrome'); process.exit(3); }
try { const r = await fetch(base + '/team?project=' + encodeURIComponent(proj)); if (!r.ok) throw 0; } catch { console.log('not yet · server does not answer'); process.exit(3); }

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'hx-detail-'));
const port = 9700 + Math.floor(Math.random() * 200);
const ch = spawn(CHROME, ['--headless=new', '--remote-debugging-port=' + port, '--user-data-dir=' + dir, '--no-first-run', 'about:blank'], { stdio: 'ignore' });
const done = (code) => { try { ch.kill(); } catch {} try { fs.rmSync(dir, { recursive: true, force: true }); } catch {} process.exit(code); };
setTimeout(() => { console.log('fail · timed out'); done(1); }, 120000);

let list;
for (let i = 0; i < 40; i++) { try { list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); if (list.find((t) => t.type === 'page')) break; } catch {} await sleep(300); }
const ws = new WebSocket(list.find((t) => t.type === 'page').webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let id = 0; const pend = {};
ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pend[d.id]) { pend[d.id](d); delete pend[d.id]; } };
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pend[i] = r; ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (expr) => { const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails)); return r.result?.result?.value; };

const INJECT = `(() => {
  const d = document.querySelector('#t-detail'), L = document.querySelector('#t-list'); if (!d || !L) return 'no-detail';
  const words = (n) => Array.from({ length: n }, (_, i) => '문장' + i + ' 길게 이어지는 본문 글자').join(' ');
  d.innerHTML = '<div class="card" id="fx-card"><h1>519. 능곡역세권을 첫 등록 구역으로 넣으려면 시·구 공문이 필요합니다(521 B). 추진위가 보낸 자료 중 동의서 연번 부여 공문과 그에 낸 구역계를 Mac 의 한 폴더에 두고</h1><div>확인함 · 17:34</div>'
    + Array.from({ length: 24 }, () => '<p>' + words(40) + '</p>').join('') + '<p id="fx-end">END-OF-BODY</p></div>';
  const kids = [...L.children].filter((k) => !k.dataset.fx); if (!kids.length) return 'no-rows';
  for (let n = 0; L.offsetHeight < 1000 && n < 60; n++) for (const k of kids) { const c = k.cloneNode(true); c.dataset.fx = '1'; L.appendChild(c); }
  if (!document.getElementById('fx-tray')) { const t = document.createElement('div'); t.id = 'fx-tray'; t.style.height = '420px'; document.querySelector('.tgrid').after(t); }
  return 'ok';
})()`;
const MEASURE = `(() => {
  const d = document.querySelector('#t-detail'), r = getComputedStyle(document.documentElement);
  const stick = parseFloat(r.getPropertyValue('--stick')) || 0, tail = parseFloat(r.getPropertyValue('--tail')) || 0;
  const ch = d.clientHeight, sh = d.scrollHeight, oy = getComputedStyle(d).overflowY, stacked = d.classList.contains('sd-stacked');
  d.scrollTop = d.scrollHeight;
  const end = document.getElementById('fx-end'), q = d.getBoundingClientRect(), e = end ? end.getBoundingClientRect() : null;
  d.scrollTop = 0;
  return { ch, sh, oy, stacked, stick, tail, vh: innerHeight, endIn: !!e && e.bottom <= q.bottom + 1 && e.bottom > q.top, top: Math.round(q.top), bottom: Math.round(q.bottom) };
})()`;

let pass = 0, fail = 0; const bad = [];
const check = (name, ok, why) => { if (ok) pass++; else { fail++; bad.push(`FAIL ${name}: ${why}`); } };
for (const [w, h] of [[1280, 900], [1600, 1000], [1280, 700]]) {
  await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', { url: `${base}/team?project=${encodeURIComponent(proj)}#turn` });
  let ready = false;
  for (let i = 0; i < 50 && !ready; i++) { await sleep(300); ready = (await ev(`!!document.querySelector('#t-list') && document.querySelector('#t-list').children.length>0`).catch(() => false)); }
  if (!ready) { console.log('not yet · My turn has no rows in project ' + proj); done(3); }
  for (const step of ['first', 'J', 'K']) {
    if (step !== 'first') { await ev(`document.dispatchEvent(new KeyboardEvent('keydown',{key:'${step.toLowerCase()}',bubbles:true}))`); await sleep(400); }
    const inj = await ev(INJECT); if (inj !== 'ok') { console.log('not yet · ' + inj); done(3); }
    await sleep(600);
    const m = await ev(MEASURE), name = `${w}x${h} ${step}`;
    if (m.stacked) { check(name, false, 'detail is stacked under the list at this width'); continue; }
    const room = m.vh - m.stick - 16;
    check(name + ' scroll', m.sh <= m.ch || /auto|scroll/.test(m.oy), `overflow-y ${m.oy} with scrollHeight ${m.sh} > clientHeight ${m.ch}`);
    check(name + ' end reachable', m.sh <= m.ch || m.endIn, `end of the body is cut: card ${m.top}..${m.bottom}`);
    check(name + ' uses its room', m.ch >= Math.min(m.sh, Math.floor(room * 0.5)), `card ${m.ch}px of ${room}px room (tail ${m.tail}px, body ${m.sh}px)`);
  }
}
console.log(`pass ${pass} · fail ${fail}`);
for (const b of bad) console.log(b);
done(fail ? 1 : 0);
