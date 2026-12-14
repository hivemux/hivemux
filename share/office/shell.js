// The office's frame for Team, Docs and an extension's page (not the bee office): a thin rail at the left with the
// project picker and the menu, the page beside it, and a command palette on ⌘K (switch project, go to a page). It takes
// the parts the page already has in its top bar (menu, picker, chips, buttons, the colour button) and moves them, so
// every id the page's script uses stays where it was. Loaded at the end of the body, with share/office/design.css.
// 팀, 문서, 확장 페이지의 틀 (벌 사무실은 아님): 왼쪽 얇은 막대에 프로젝트 고르개와 메뉴, 옆에 페이지, ⌘K 명령 팔레트
// (프로젝트 바꾸기, 페이지 가기). 페이지가 위 막대에 이미 가진 부품 (메뉴, 고르개, 칩, 단추, 색 단추) 을 옮겨 오니, 페이지
// 스크립트가 쓰는 id 는 그대로다. body 끝에서 share/office/design.css 와 함께 읽는다.
'use strict';
(() => {
  const root = document.documentElement;
  const show = () => root.classList.add('hm-shell');
  setTimeout(show, 1500);      // whatever goes wrong below, the page shows / 아래에서 무엇이 잘못돼도 페이지는 보인다
  const L = () => root.lang || 'ko';
  const tr = (ko, en) => (globalThis.hmTr ? globalThis.hmTr(L(), ko, en) : L() === 'ko' ? ko : en);
  function build() {
    const head = document.querySelector('header.top');
    if (!head || document.querySelector('.shell')) return show();
    const nav = head.querySelector('nav.seg.nav'), picker = head.querySelector('.picker'), brand = head.querySelector('.brand');
    const strip = document.createElement('div'); strip.className = 'strip';
    for (const sel of ['#chips', '#topact']) { const el = head.querySelector(sel); if (el) strip.append(el); }
    const rail = document.createElement('aside'); rail.className = 'rail';
    const foot = document.createElement('div'); foot.className = 'foot';
    const theme = head.querySelector('.hm-theme'); if (theme) foot.append(theme);
    const k = document.createElement('kbd'); k.textContent = '⌘K'; k.title = tr('프로젝트와 화면 찾기', 'Find a project or a page'); k.onclick = () => palette(true);
    foot.append(k);
    if (brand) rail.append(brand);
    if (picker) rail.append(picker);
    if (nav) rail.append(nav);
    rail.append(foot);
    const content = document.createElement('div'); content.className = 'content'; content.append(strip);
    for (const n of [...document.body.childNodes]) if (n !== head && !(n.nodeType === 1 && n.tagName === 'SCRIPT')) content.append(n);
    const shell = document.createElement('div'); shell.className = 'shell'; shell.append(rail, content);
    document.body.prepend(shell);
    head.hidden = true;        // stays in the page: its script measures it / 페이지 안에 남는다: 스크립트가 잰다
    if (picker) hmProject.enhance(picker.querySelector('select'));
    show();
  }

  // ── something is loading: a thin line along the top of the page after 400 ms of waiting, so a slow answer never looks like nothing happened
  // (the page's own polling every few seconds is not shown) / 무언가 불러오는 중: 400ms 넘게 기다리면 페이지 맨 위에 얇은 선. 느린 답이 아무 일 없는 것처럼 보이지 않게 (몇 초마다 하는 자동 새로고침은 보이지 않는다)
  let busy = 0, line = null, timer = null;
  const polled = u => /^\/(heartbeat|alive|ext\/list|projects|state)\b|\/x\/[a-z0-9-]+\/data|\/team\/state/.test(String(u).replace(location.origin, ''));
  const orig = window.fetch.bind(window);
  window.fetch = (u, o) => {
    const quiet = polled(u) || (o && o.cache === 'no-store' && !(o && o.method));
    if (quiet) return orig(u, o);
    busy++;
    clearTimeout(timer); timer = setTimeout(() => {
      if (!busy) return;
      if (!line) { line = document.createElement('div'); line.className = 'hm-load'; document.body.append(line); }
      line.hidden = false;
    }, 400);
    const done = () => { if (--busy <= 0) { busy = 0; clearTimeout(timer); if (line) line.hidden = true; } };
    return orig(u, o).then(r => { done(); return r; }, e => { done(); throw e; });
  };

  // ── the palette: ⌘K / Ctrl+K / "/" outside a field / 팔레트 ──
  let box = null, items = [], cur = 0, projects = [];
  function palette(open) {
    if (box && !open) { box.remove(); box = null; return; }
    if (box) return;
    box = document.createElement('div');
    box.setAttribute('style', 'position:fixed;inset:0;z-index:1000;background:rgba(0,0,0,.28);display:flex;justify-content:center;align-items:flex-start;padding-top:12vh');
    box.innerHTML = `<div role="dialog" aria-label="${tr('찾기', 'Find')}" style="width:min(520px,92vw);background:var(--panel);border:1px solid var(--edge);border-radius:12px;box-shadow:var(--pop);overflow:hidden">
      <input id="hm-q" placeholder="${tr('프로젝트나 화면 이름', 'A project or page name')}" autocomplete="off" spellcheck="false" style="width:100%;border:0;border-bottom:1px solid var(--line);border-radius:0;background:none;padding:14px 16px;font-size:14px;outline:none">
      <div id="hm-list" style="max-height:50vh;overflow:auto;padding:6px"></div></div>`;
    document.body.append(box);
    box.onclick = e => { if (e.target === box) palette(false); };
    const q = box.querySelector('#hm-q');
    q.oninput = () => draw(q.value); q.focus();
    q.onkeydown = e => {
      if (e.key === 'Escape') palette(false);
      else if (e.key === 'ArrowDown') { cur = Math.min(items.length - 1, cur + 1); mark(); e.preventDefault(); }
      else if (e.key === 'ArrowUp') { cur = Math.max(0, cur - 1); mark(); e.preventDefault(); }
      else if (e.key === 'Enter' && items[cur]) { const it = items[cur]; palette(false); it.go(); }
    };
    fetch('/projects', { cache: 'no-store' }).then(r => r.json()).then(d => { projects = d.projects || []; draw(q.value); }).catch(() => {});
    draw('');
  }
  function mark() {
    box.querySelectorAll('[data-i]').forEach(el => { const on = +el.dataset.i === cur; el.style.background = on ? 'var(--accent-bg)' : ''; if (on) el.scrollIntoView({ block: 'nearest' }); });
  }
  function draw(text) {
    const t = text.trim().toLowerCase(), cp = hmProject.get();
    const pages = [...document.querySelectorAll('.rail nav a')].map(a => ({ kind: tr('화면', 'Page'), label: a.textContent, go: () => { location.href = a.getAttribute('href'); } }));
    const projs = projects.map(p => ({ kind: tr('프로젝트', 'Project'), label: (p.mac ? '⇄ ' + p.mac + ' · ' : '') + p.name + hmProject.mark(p) + (p.name === cp.name && (p.ssh || '') === cp.ssh ? '  ✓' : ''), go: () => hmProject.set(p.name, p.ssh || '') }));
    items = [...projs, ...pages].filter(it => !t || it.label.toLowerCase().includes(t)).slice(0, 40);
    cur = 0;
    const list = box.querySelector('#hm-list');
    list.textContent = '';
    let last = '';
    items.forEach((it, i) => {
      if (it.kind !== last) { last = it.kind; const g = document.createElement('div'); g.textContent = it.kind; g.setAttribute('style', 'font-size:11px;font-weight:650;color:var(--muted);padding:8px 10px 3px'); list.append(g); }
      const r = document.createElement('div'); r.dataset.i = i; r.textContent = it.label;
      r.setAttribute('style', 'padding:7px 10px;border-radius:7px;cursor:pointer;font-weight:550');
      r.onmouseenter = () => { cur = i; mark(); }; r.onclick = () => { palette(false); it.go(); };
      list.append(r);
    });
    if (!items.length) { const e = document.createElement('div'); e.textContent = tr('찾는 것이 없습니다', 'Nothing found'); e.setAttribute('style', 'padding:14px 10px;color:var(--muted)'); list.append(e); }
    mark();
  }
  addEventListener('keydown', e => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test((e.target.tagName || '')) || e.target.isContentEditable;
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); palette(!box); }
    else if (e.key === '/' && !typing && !box) { e.preventDefault(); palette(true); }
  });

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build); else build();
})();
