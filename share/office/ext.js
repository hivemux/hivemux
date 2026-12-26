// An entry in the office's nav (HQ, Team, Docs) for each installed extension that gives a page of its own
// (bin/hivemux-office: /ext/list, bin/hivemux_ext.py: offices). Every office page loads it; with no such extension the
// nav stays as it is. The list is asked again a few times while it is empty: the server asks the extensions only once
// a page is open, so the first answer can come late.
// 자기 페이지를 주는 설치된 확장마다 본부 메뉴 (본부, 팀, 문서) 에 하나씩 (bin/hivemux-office: /ext/list,
// bin/hivemux_ext.py: offices). 본부 페이지가 모두 읽는다. 그런 확장이 없으면 메뉴는 그대로다. 목록이 비어 있으면 몇 번
// 더 묻는다: 서버는 페이지가 열려야 확장에 묻기 시작하므로 첫 답이 늦을 수 있다.
'use strict';
(() => {
  // a page left open across a server restart (hivemux-office --restart) reloads itself once the server runs other code, but
  // never over text the person has typed and not sent: it waits until the boxes are empty and unfocused
  // 서버를 다시 띄운 뒤에도 열려 있던 페이지는 서버 코드가 바뀌면 스스로 다시 읽는다. 쓰고 안 보낸 글이 있으면 그 위로는 안 한다: 칸이 비고 포커스가 없을 때까지 기다린다
  let seen = null;
  // "typed" = a box the person edited (input event) that still holds text, or one with the cursor in it; boxes the page
  // filled itself do not count / "쓴 글" = 사람이 고친 (input 이벤트) 칸에 글이 남아 있거나, 커서가 있는 칸. 페이지가 채운 칸은 아니다
  const edited = new WeakSet();
  addEventListener('input', e => edited.add(e.target), true);
  const typed = () => !!window.hmFrameTyped || [...document.querySelectorAll('textarea, input, [contenteditable="true"]')].some(e =>
    (e === document.activeElement && !/^(checkbox|radio|button|submit)$/.test(e.type || '')) ||
    (edited.has(e) && (e.isContentEditable ? e.textContent.trim() : e.value && e.value.trim())));
  const watch = async () => {
    try {
      const b = (await (await fetch('/build', { cache: 'no-store' })).json()).build;
      if (seen === null) seen = b; else if (b !== seen && !typed()) return location.reload();
    } catch (e) { /* server down for a moment / 서버가 잠깐 없다 */ }
    setTimeout(watch, 10000);
  };
  // not in the phone app's shell: its requests go through the relay / 폰 앱의 셸에서는 안 한다: 요청이 중계를 거친다
  if (new URLSearchParams(location.search).get('shell') !== '1' && window.name !== 'hm-shell') watch();
  // the phone app's shell never shows an extension's entry: they run on the computer, not through the shell
  if (new URLSearchParams(location.search).get('shell') === '1' || window.name === 'hm-shell') return;
  const here = (location.pathname.match(/^\/x\/([a-z][a-z0-9-]*)$/) || [])[1];
  let tries = 0;
  // the entries seen last are drawn at once, so the menu does not change under the person's eyes on every page (the
  // answer below then only adds or removes what changed) / 마지막에 본 항목은 바로 그린다: 페이지마다 메뉴가 눈앞에서 바뀌지 않게
  // (아래 답은 바뀐 것만 더하고 뺀다)
  const KEY = 'hm-ext-pages';
  const show = pages => {
    const nav = document.querySelector('nav.seg.nav');
    if (!nav) return;
    const want = new Set(pages.map(p => p.mac ? p.name + '@' + p.mac : p.name));
    for (const a of nav.querySelectorAll('[data-ext]')) if (!want.has(a.dataset.ext)) a.remove();
    // a small label before the extensions' entries: they are not part of hivemux itself / 확장의 항목 앞에 작은 이름표: hivemux 자체가 아니다
    let lab = nav.querySelector('.navlabel');
    if (pages.length && !lab) { lab = document.createElement('div'); lab.className = 'navlabel'; nav.append(lab); }
    if (!pages.length && lab) lab.remove();
    if (lab) { const L = document.documentElement.lang || 'ko'; lab.textContent = globalThis.hmTr ? globalThis.hmTr(L, '확장', 'Extensions') : L === 'ko' ? '확장' : 'Extensions'; }
    for (const p of pages) {
      if (!/^[a-z][a-z0-9-]*$/.test(p.name) || (p.mac && !/^[^\s\/\\?#&]+$/.test(p.mac))) continue;
      const id = p.mac ? p.name + '@' + p.mac : p.name;      // a connected Mac's page has its own entry / 붙어 있는 Mac 의 페이지는 자기 항목
      let a = [...nav.querySelectorAll('[data-ext]')].find(x => x.dataset.ext === id);
      if (!a) { a = document.createElement('a'); a.href = '/x/' + p.name + (p.mac ? '?mac=' + encodeURIComponent(p.mac) : ''); a.dataset.ext = id; nav.append(a); }
      if (a.dataset.lbl !== p.label + '|' + (p.mac || '')) { a.dataset.lbl = p.label + '|' + (p.mac || ''); a.textContent = p.label; a.title = p.mac || ''; const sh = p.mac ? p.mac.split('@').pop().split('.')[0] : ''; if (sh && !p.label.includes(sh)) { const m = document.createElement('span'); m.className = 'ext-mac'; m.textContent = sh; a.append(m); } }
      if (p.name === here && (new URLSearchParams(location.search).get('mac') || '') === (p.mac || '')) a.setAttribute('aria-current', 'page');
    }
  };
  try { show(JSON.parse(localStorage.getItem(KEY) || '[]')); } catch (e) { /* none yet / 아직 없다 */ }
  const relabel = () => { const l = document.querySelector('nav.seg.nav .navlabel'); if (l) l.textContent = globalThis.hmTr ? globalThis.hmTr(document.documentElement.lang || 'ko', '확장', 'Extensions') : l.textContent; };
  addEventListener('hm-lang', relabel);
  // a page sets its UI language on <html lang> after this script ran / 페이지는 이 스크립트 뒤에 <html lang> 을 정한다
  new MutationObserver(relabel).observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
  async function add() {
    let pages = [];
    try { pages = (await (await fetch('/ext/list', { cache: 'no-store' })).json()).pages || []; } catch (e) { /* again below / 아래에서 다시 */ }
    if (pages.length || tries >= 3) { show(pages); try { localStorage.setItem(KEY, JSON.stringify(pages)); } catch (e) { /* private window / 사생활 보호 창 */ } }
    if (!pages.length && ++tries < 4) setTimeout(add, 4000);
  }
  add();
})();
