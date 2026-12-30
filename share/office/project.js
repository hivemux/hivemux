// The project the person is working on, one choice for every office page (Team, Docs, an extension's page): picked in
// one, followed by the others. Kept in the pages' shared storage (localStorage 'hm-project': {name, ssh}); a page that
// is open in another tab or window hears the change (storage event) and follows. ssh is the connected computer the
// project lives on, "" for this one.
// 사람이 일하는 프로젝트. 모든 본부 페이지 (팀, 문서, 확장의 페이지) 에 하나의 선택: 한 곳에서 고르면 다른 곳이 따른다.
// 페이지들이 함께 쓰는 저장소 (localStorage 'hm-project': {name, ssh}) 에 두고, 다른 탭이나 창에 열린 페이지는 바뀜
// (storage 이벤트) 을 듣고 따른다. ssh 는 프로젝트가 있는 붙어 있는 컴퓨터, 이 컴퓨터면 "".
'use strict';
(() => {
  const KEY = 'hm-project';
  const get = () => { try { const o = JSON.parse(localStorage.getItem(KEY) || '{}'); return { name: String(o.name || ''), ssh: String(o.ssh || '') }; } catch (e) { return { name: '', ssh: '' }; } };
  const set = (name, ssh = '') => {
    const was = get();
    if (was.name === name && was.ssh === (ssh || '')) return;
    try { localStorage.setItem(KEY, JSON.stringify({ name, ssh: ssh || '' })); } catch (e) { /* private window / 사생활 보호 창 */ }
    dispatchEvent(new Event('hm-project'));      // this window; other windows hear 'storage' / 이 창. 다른 창은 'storage' 를 듣는다
  };
  const onchange = fn => { addEventListener('storage', e => { if (e.key === KEY) fn(get()); }); addEventListener('hm-project', () => fn(get())); };
  // what an extension says it works on (Autopilot on): shown beside the project / 확장이 일한다고 한 것 (오토파일럿 켜짐): 프로젝트 옆에 보인다
  const tr = (ko, en) => { const L = document.documentElement.lang || 'ko'; return globalThis.hmTr ? globalThis.hmTr(L, ko, en) : L === 'ko' ? ko : en; };
  const mark = p => (p.marks && p.marks.length ? '  \u25c9 ' + p.marks.join(', ') : '');
  const esc = x => String(x ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  // the data of a project, as attributes of its <option>: the dropdown below draws from them / 프로젝트의 자료를 <option> 의 속성으로: 아래 드롭다운이 이것으로 그린다
  const optAttrs = p => ` data-name="${esc(p.name)}" data-team="${p.team ? 1 : 0}" data-mac="${esc(p.mac || '')}" data-marks="${esc((p.marks || []).join('\u0001'))}" data-turn="${+p.turn || 0}"`;
  // Fills a <select> with the projects to pick from and keeps it in step with the shared choice; `pick(name, ssh)` is called
  // when the person chooses. 프로젝트를 고르는 <select> 를 채우고 공유된 선택과 맞춘다. 고르면 `pick(name, ssh)` 를 부른다
  const SHELL = typeof window !== 'undefined' && (new URLSearchParams(location.search).get('shell') === '1' || window.name === 'hm-shell');   // the app shell: no network or navigation of its own / 앱 셸
  const picker = async (sel, pick) => {
    if (SHELL) return;
    let list = [];
    const draw = () => {
      const cur = get();
      sel.innerHTML = list.map((p, i) => `<option value="${i}"${optAttrs(p)}${p.name === cur.name && (p.ssh || '') === cur.ssh ? ' selected' : ''}>${p.mac ? '\u21c4 ' + p.mac + ' \u00b7 ' : ''}${(p.name + mark(p)).replace(/&/g, '&amp;').replace(/</g, '&lt;')}</option>`).join('');
    };
    // the list seen last is drawn at once (no empty box on every page), then the fresh one / 마지막에 본 목록을 바로 그린다 (페이지마다 빈 상자가 보이지 않게). 그다음 새 목록
    try { list = JSON.parse(localStorage.getItem('hm-projects') || '[]'); } catch (e) { list = []; }
    if (list.length) draw();
    try { list = (await (await fetch('/projects', { cache: 'no-store' })).json()).projects || []; } catch (e) { return; }
    try { localStorage.setItem('hm-projects', JSON.stringify(list)); } catch (e) { /* private window / 사생활 보호 창 */ }
    dispatchEvent(new Event('hm-projects'));
    const cur = get();
    if (list.length && !list.some(p => p.name === cur.name && (p.ssh || '') === cur.ssh)) {   // none picked yet, or it closed / 아직 고른 것이 없거나 닫혔다
      const p = list.find(p => p.team) || list[0]; set(p.name, p.ssh || ''); if (pick) pick(p.name, p.ssh || '');
    }
    draw();
    sel.onchange = () => { const p = list[+sel.value]; if (p) set(p.name, p.ssh || ''); };   // onchange below follows / 아래 onchange 가 따른다
    onchange(() => { draw(); if (pick) pick(get().name, get().ssh); });
  };

  // ── right-click on a project: the items extensions put in its menu (the same as the sidebar's right-click menu; README:
  // extensions), asked when it opens: POST /project/menu {name} -> {items:[{label, state}]}, a pick -> /project/menu-run {name, i}.
  // Nothing opens when no extension has an item. Projects on a connected Mac have none here.
  // 프로젝트에서 오른쪽 클릭: 확장이 그 메뉴에 넣은 항목 (사이드바 오른쪽 클릭 메뉴와 같다). 열 때 묻는다. 항목이 없으면 열리지 않는다
  let ctx = null;
  const ctxClose = () => { if (ctx) { ctx.remove(); ctx = null; } };
  const ctxMenu = async (name, x, y) => {
    if (SHELL) return;
    ctxClose();
    const post = (u, b) => fetch(u, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }).then(r => r.json());
    let items = [];
    try { items = (await post('/project/menu', { name })).items || []; } catch (e) { return; }
    if (!items.length) return;
    ctx = document.createElement('div'); ctx.className = 'hm-dd-pop hm-ctx'; ctx.setAttribute('role', 'menu'); ctx.style.width = 'auto'; ctx.style.minWidth = '180px';
    ctx.innerHTML = `<div class="hm-dd-list">` + items.map((it, i) => `<div class="hm-dd-opt" role="menuitem" data-i="${i}"><span class="hm-dd-name">${it.state === 'on' ? '\u25cf ' : it.state === 'off' ? '\u25cb ' : ''}${esc(it.label)}</span></div>`).join('') + `</div>`;
    document.body.append(ctx); if (globalThis.hmScale) hmScale.dress(ctx);
    const z = (globalThis.hmScale && hmScale.get()) || 1;
    ctx.style.left = Math.max(8, Math.min(x / z, innerWidth / z - 220)) + 'px'; ctx.style.top = Math.max(8, Math.min(y / z, innerHeight / z - 40 * items.length - 16)) + 'px';
    ctx.onmousemove = e => { const o = e.target.closest('.hm-dd-opt'); ctx.querySelectorAll('.hm-dd-opt').forEach(el => el.classList.toggle('hot', el === o)); };
    ctx.onclick = async e => {
      const o = e.target.closest('.hm-dd-opt'); if (!o) return;
      ctxClose();
      try { const r = await post('/project/menu-run', { name, i: +o.dataset.i }); if (r.url) window.open(r.url, '_blank', 'noopener'); } catch (err) { /* nothing to do / 할 것 없다 */ }
    };
    const away = e => { if (!ctx || !ctx.contains(e.target)) { ctxClose(); removeEventListener('mousedown', away, true); removeEventListener('keydown', esc2, true); } };
    const esc2 = e => { if (e.key === 'Escape') away({ target: document.body }); };
    addEventListener('mousedown', away, true); addEventListener('keydown', esc2, true);
  };
  const ctxOn = (el, who) => el.addEventListener('contextmenu', e => { const p = who(e); if (p && p.name && !p.mac) { e.preventDefault(); e.stopPropagation(); ctxMenu(p.name, e.clientX, e.clientY); } });

  // ── the dropdown: our own, instead of the system's, so it can show what the system's cannot (a project's team, the
  // extensions working on it, the Mac it lives on). The <select> stays (hidden): every page's script keeps using it, and
  // choosing here sets it and fires its 'change'. / 시스템 것 대신 우리 드롭다운: 시스템 것이 못 보여 주는 것 (팀, 일하는 확장, 있는 Mac)
  // 을 보인다. <select> 는 숨겨서 남는다: 페이지 스크립트는 그대로 쓰고, 여기서 고르면 그것을 바꾸고 'change' 를 낸다.
  const enhance = sel => {
    if (!sel || sel.dataset.hmDd) return;
    sel.dataset.hmDd = '1'; sel.classList.add('hm-dd-src');
    const root = document.createElement('div'); root.className = 'hm-dd';
    const btn = document.createElement('button'); btn.type = 'button'; btn.className = 'hm-dd-btn'; btn.setAttribute('aria-haspopup', 'listbox'); btn.setAttribute('aria-expanded', 'false');
    root.append(btn); sel.after(root);
    let pop = null, q = '', cur = 0, shown = [], home = false;   // home: the next draw puts the highlight on the current project, centered
    const items = () => [...sel.options].map(o => ({ i: o.index, name: o.dataset.name || o.textContent, team: o.dataset.team === '1', mac: o.dataset.mac || '', turn: +o.dataset.turn || 0, marks: (o.dataset.marks || '').split('\u0001').filter(Boolean), on: o.selected }));
    const chips = (it, small) => (it.turn ? `<span class="hm-turn${small ? ' sm' : ''}">${it.turn}</span>` : '') + it.marks.map(m => `<span class="hm-chip${small ? ' sm' : ''}">${esc(m)}</span>`).join('');
    const drawBtn = () => {
      const it = items().find(x => x.on) || items()[0];
      // dot + name + a line under it (the Mac, and how many roles work: the team page tells it in <html data-hm-sub>) / 점 + 이름 + 아래 줄 (Mac, 일하는 역할 수: 팀 화면이 <html data-hm-sub> 로 알린다)
      const sub = it ? [it.mac, it.on ? document.documentElement.dataset.hmSub || '' : ''].filter(Boolean).join(' \u00b7 ') : '';
      btn.innerHTML = it ? `<span class="hm-dd-dot ${it.turn ? 'wait' : it.on && document.documentElement.dataset.hmRun === '1' ? 'run' : ''}"></span><span class="hm-dd-txt"><span class="hm-dd-name">${it.mac ? '\u21c4 ' : ''}${esc(it.name)}</span>${sub ? `<span class="hm-dd-sub">${esc(sub)}</span>` : ''}</span>${chips(it, true)}<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 9l5-5 5 5M7 15l5 5 5-5"/></svg>` : '';
      btn.title = it ? it.name : '';
    };
    const close = () => { if (!pop) return; pop.remove(); pop = null; btn.setAttribute('aria-expanded', 'false'); document.removeEventListener('mousedown', away, true); };
    const away = e => { if (pop && !pop.contains(e.target) && !root.contains(e.target)) close(); };
    const pick = i => { close(); sel.selectedIndex = i; sel.dispatchEvent(new Event('change', { bubbles: true })); drawBtn(); btn.focus(); };
    const drawList = () => {
      const t = q.trim().toLowerCase(), all = items().filter(x => !t || x.name.toLowerCase().includes(t) || x.marks.join(' ').toLowerCase().includes(t));
      // the ones with an extension working on them first, then the rest, each group by Mac / 확장이 일하는 프로젝트 먼저, 그다음 나머지. Mac 별로
      shown = [...all.filter(x => x.turn && !x.mac), ...all.filter(x => !x.turn && x.marks.length && !x.mac), ...all.filter(x => !x.turn && !x.marks.length && !x.mac), ...all.filter(x => x.mac)];
      if (home) cur = Math.max(0, shown.findIndex(x => x.on));   // cur indexes `shown` (sorted), not the options
      cur = Math.max(0, Math.min(cur, shown.length - 1));
      const list = pop.querySelector('.hm-dd-list'), top = list.scrollTop;
      let last = null, html = '';
      shown.forEach((x, k) => {
        const g = x.mac ? '\u21c4 ' + x.mac : x.turn ? tr('\ub098\ub97c \uae30\ub2e4\ub9ac\ub294 \ud504\ub85c\uc81d\ud2b8', 'Waiting for me') : '';
        if (g !== last && g) html += `<div class="hm-dd-grp">${esc(g)}</div>`;
        last = g;
        html += `<div class="hm-dd-opt${k === cur ? ' hot' : ''}${x.on ? ' on' : ''}" role="option" aria-selected="${x.on}" data-k="${k}"><span class="hm-dd-name">${esc(x.name)}</span>${x.team ? '<span class="hm-dd-team"></span>' : ''}${chips(x)}<svg class="ck" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7"/></svg></div>`;
      });
      list.innerHTML = html || `<div class="hm-dd-none">\u2014</div>`;
      list.scrollTop = top;
      const hot = list.querySelector('.hot'); if (hot) hot.scrollIntoView({ block: home ? 'center' : 'nearest' });
      home = false;
    };
    const open = () => {
      if (pop) return close();
      q = ''; home = true;
      const L = document.documentElement.lang || 'ko', ph = globalThis.hmTr ? globalThis.hmTr(L, '프로젝트 찾기', 'Find a project') : L === 'ko' ? '프로젝트 찾기' : 'Find a project';
      pop = document.createElement('div'); pop.className = 'hm-dd-pop'; pop.setAttribute('role', 'listbox');
      pop.innerHTML = `<input class="hm-dd-q" type="text" autocomplete="off" spellcheck="false" aria-label="${esc(ph)}" placeholder="${esc(ph)}"><div class="hm-dd-list"></div>`;
      document.body.append(pop); if (globalThis.hmScale) hmScale.dress(pop);
      const r = btn.getBoundingClientRect();
      const z = (globalThis.hmScale && hmScale.get()) || 1;     // the page is drawn at that zoom: its pixels are the screen's divided by it / 페이지가 그 배율로 그려진다: 화면 픽셀을 그것으로 나눈 것
      pop.style.left = Math.max(8, Math.min(r.left / z, innerWidth / z - 300)) + 'px'; pop.style.top = (r.bottom / z + 4) + 'px'; pop.style.minWidth = Math.max(r.width / z, 260) + 'px';
      btn.setAttribute('aria-expanded', 'true'); drawList();
      const qi = pop.querySelector('.hm-dd-q'); qi.focus();
      qi.oninput = () => { q = qi.value; cur = 0; home = !q.trim(); drawList(); };
      qi.onkeydown = e => {
        if (e.key === 'Escape') { close(); btn.focus(); }
        else if (e.key === 'ArrowDown') { cur = Math.min(shown.length - 1, cur + 1); drawList(); e.preventDefault(); }
        else if (e.key === 'ArrowUp') { cur = Math.max(0, cur - 1); drawList(); e.preventDefault(); }
        else if (e.key === 'Enter' && shown[cur]) { pick(shown[cur].i); e.preventDefault(); }
      };
      pop.onclick = e => { const o = e.target.closest('.hm-dd-opt'); if (o) pick(shown[+o.dataset.k].i); };
      ctxOn(pop, e => { const o = e.target.closest('.hm-dd-opt'); return o && shown[+o.dataset.k]; });
      pop.onmousemove = e => { const o = e.target.closest('.hm-dd-opt'); if (o && +o.dataset.k !== cur) { cur = +o.dataset.k; pop.querySelectorAll('.hm-dd-opt').forEach(el => el.classList.toggle('hot', +el.dataset.k === cur)); } };
      document.addEventListener('mousedown', away, true);
    };
    btn.onclick = open;
    ctxOn(btn, () => items().find(x => x.on));
    btn.onkeydown = e => { if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (!pop) open(); } };
    new MutationObserver(() => { drawBtn(); if (pop) drawList(); }).observe(sel, { childList: true, subtree: true, attributes: true });
    addEventListener('hm-sub', drawBtn);
    sel.addEventListener('change', drawBtn);
    drawBtn();
  };
  // where the office sends this window (bin/hivemux-office take_nav, d = its answer): d.nav a path, or d.home from the office button
  // on this computer's own screen, which takes a page about another computer (away) to this one's building and leaves the rest.
  // True when it goes. / 본부이 이 창을 보내는 곳: d.nav 경로, 또는 이 컴퓨터 화면의 본부 버튼이 보낸 d.home: 다른 컴퓨터를 보는 페이지만 이 컴퓨터 건물로
  const follow = (d, away = !!get().ssh) => {
    if (SHELL) return false;
    const to = d && d.home ? (away ? '/' : '') : (d && d.nav) || '';
    if (!to || to === location.pathname + location.search) return false;
    location.href = to; return true;
  };
  globalThis.hmProject = { get, set, onchange, picker, mark, enhance, optAttrs, menu: ctxMenu, menuOn: ctxOn, follow };
})();
