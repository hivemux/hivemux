// usage: node preview-scroll.mjs <base-url> [project]  — long file in the preview panel keeps scrolling after resize (stubs file + every non-GET)
import { chromium } from 'playwright';
const base = process.argv[2], proj = process.argv[3] || 'hivemux';
let pass = 0, bad = 0;
const ok = (c, m) => { if (c) pass++; else { bad++; console.log('FAIL', m); } };
const b = await chromium.launch();
const LONG = Array.from({ length: 400 }, (_, i) => `line ${i} lorem ipsum dolor sit amet`).join('\n');
for (const scale of [1, 1.25]) for (const kind of ['txt', 'html', 'md']) {
  const c = await b.newContext({ viewport: { width: 1440, height: 800 } });
  const pg = await c.newPage();
  await pg.addInitScript(s => { try { localStorage.removeItem('hivemux-qprev-w'); } catch (e) {} }, 0);
  await pg.route('**/*', async r => {
    const u = r.request().url(), m = r.request().method();
    if (m !== 'GET') return r.fulfill({ json: { ok: true } });
    if (/\/team\/file\?/.test(u)) return r.fulfill({ contentType: kind === 'html' ? 'text/html' : 'text/plain', body: kind === 'html' ? '<pre>' + LONG + '</pre>' : LONG });
    if (!/\/team\/state/.test(u)) return r.continue();
    let res, d; try { res = await r.fetch(); d = await res.json(); } catch (e) { return; }
    if (d.project && d.project.team) { const role = d.project.team.roles[0].id; d.project.team.questions = [{ i: 1, head: 'Q1', role, body: `Look at docs/long.${kind} first\nA. yes\nB. no` }]; }
    r.fulfill({ response: res, json: d }).catch(() => {});
  });
  await pg.goto(`${base}/team?project=${proj}&skin=a#turn`);
  if (scale !== 1) await pg.evaluate(s => { document.documentElement.style.zoom = s; }, scale);
  await pg.waitForSelector('[data-act=qprev]', { timeout: 20000 });
  await pg.click('[data-act=qprev]');
  const qp = pg.locator('#qprev .qp'); await qp.waitFor();
  const tag = `${kind}@${scale}`;
  const frame = kind === 'html' ? pg.frameLocator('#qprev iframe') : null;
  if (frame) await frame.locator('pre').waitFor(); else await pg.waitForSelector('#qprevtxt pre, #qprevtxt');
  const top = () => kind === 'html' ? frame.locator('html').evaluate(() => document.scrollingElement.scrollTop) : pg.locator('#qprev .txt').evaluate(e => e.scrollTop);
  const wheel = async () => { const bb = await qp.boundingBox(); await pg.mouse.move(bb.x + bb.width / 2, bb.y + 400); const t0 = await top(); await pg.mouse.wheel(0, 300); await pg.waitForTimeout(250); return (await top()) > t0; };
  const drag = async dx => { const bb = await pg.locator('#qprev .qpg').boundingBox(), x = bb.x + bb.width / 2, y = bb.y + 300; await pg.mouse.move(x, y); await pg.mouse.down(); await pg.mouse.move(x + dx, y, { steps: 6 }); await pg.mouse.up(); await pg.waitForTimeout(100); };
  const clean = async m => { ok(!(await pg.evaluate(() => document.querySelector('#qprev').classList.contains('drag'))), `${tag} ${m} no .drag`); if (kind === 'html') ok(await pg.locator('#qprev iframe').evaluate(e => getComputedStyle(e).pointerEvents) !== 'none', `${tag} ${m} iframe pointer-events`); };
  ok(await wheel(), `${tag} scrolls before resize`);
  await drag(-120); await clean('-120'); ok(await wheel(), `${tag} scrolls after drag -120`);
  await drag(60); await clean('+60'); ok(await wheel(), `${tag} scrolls after drag +60`);
  await pg.locator('#qprev .qpg').dblclick(); ok(await wheel(), `${tag} scrolls after dblclick wide`);
  await pg.locator('#qprev .qpg').dblclick(); await clean('back'); ok(await wheel(), `${tag} scrolls after dblclick back`);
  // a press whose release never arrived: the next move with no button ends it, the iframe takes wheel again
  { const bb = await pg.locator('#qprev .qpg').boundingBox(); await pg.mouse.move(bb.x + 4, bb.y + 300); await pg.mouse.down();
    await pg.evaluate(() => { const g = document.querySelector('#qprev .qpg'); g.dispatchEvent(new PointerEvent('pointermove', { buttons: 0, clientX: 300, clientY: 300, bubbles: true })); });
    await clean('lost release'); await pg.mouse.up(); ok(await wheel(), `${tag} scrolls after a lost release`); }
  await c.close();
}
console.log(`pass ${pass} fail ${bad}`); await b.close(); process.exit(bad ? 1 : 0);
