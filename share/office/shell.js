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
  // a page sets <html lang> once its data arrives (after the frame is built): redraw what the frame wrote in the old language
  // 페이지가 자료가 온 뒤에 <html lang> 을 바꾼다 (틀을 만든 뒤): 옛 언어로 쓴 틀의 글을 다시 그린다
  { let last = root.lang; new MutationObserver(() => { if (root.lang !== last) { last = root.lang; dispatchEvent(new Event('hm-lang')); } }).observe(root, { attributes: true, attributeFilter: ['lang'] }); }
  function build() {
    const head = document.querySelector('header.top');
    if (!head || document.querySelector('.hm-frame')) return show();
    const nav = head.querySelector('nav.seg.nav'), picker = head.querySelector('.picker'), brand = head.querySelector('.brand');
    const strip = document.createElement('div'); strip.className = 'strip';
    for (const sel of ['#chips', '#topact']) { const el = head.querySelector(sel); if (el) strip.append(el); }
    const rail = document.createElement('aside'); rail.className = 'rail';
    const foot = document.createElement('div'); foot.className = 'foot';
    const theme = head.querySelector('.hm-theme'); if (theme) foot.append(theme);
    // light / dark as two parts (theme A); the part already on, pressed again, follows the system again
    // 밝게 / 어둡게 두 칸 (테마 A). 켜진 칸을 다시 누르면 시스템을 따른다
    const seg = document.createElement('div'); seg.className = 'seg hm-mode'; seg.setAttribute('role', 'group');
    const drawSeg = () => {
      const dk = hmTheme.dark(), auto = hmTheme.get() === 'auto';
      seg.setAttribute('aria-label', tr('화면 색', 'Colours'));
      seg.title = auto ? tr('시스템을 따름', 'Follows the system') : tr('켜진 쪽을 다시 누르면 시스템을 따름', 'Press the lit one again to follow the system');
      seg.textContent = '';
      for (const [k, ko, en] of [['light', '밝게', 'Light'], ['dark', '어둡게', 'Dark']]) {
        const b = document.createElement('button'); b.type = 'button'; b.textContent = tr(ko, en);
        const on = (k === 'dark') === dk; b.className = on ? 'on' : ''; b.setAttribute('aria-pressed', on);
        b.onclick = () => hmTheme.set(on && !auto ? 'auto' : k); seg.append(b);
      }
    };
    if (globalThis.hmTheme) { drawSeg(); addEventListener('hm-theme', drawSeg); addEventListener('hm-lang', drawSeg); foot.prepend(seg); }
    const k = document.createElement('kbd'); k.textContent = '⌘K'; k.title = tr('프로젝트와 화면 찾기', 'Find a project or a page'); k.onclick = () => palette(true);
    const fs = document.createElement('button'); fs.type = 'button'; fs.className = 'hm-fs'; fs.textContent = 'Aa';
    fs.title = tr('글자 크기', 'Text size'); fs.setAttribute('aria-label', fs.title); fs.onclick = () => sizeMenu(fs);
    foot.append(fs, k);
    if (brand) {
      rail.append(brand);
      // the version, right of the name / 이름 오른쪽에 버전
      const v = document.createElement('span'); v.className = 'ver'; brand.append(v);
      fetch('/ping', { cache: 'no-store' }).then(r => r.text()).then(t => { const m = /\s(\d+\.\d+\.\d+)(?:[.\s]|$)/.exec(t); v.textContent = m ? m[1] : ''; }).catch(() => {});
    }
    if (picker) rail.append(picker);
    // "my turn": what waits for the person, summed over every project; hidden at 0. Goes to the project that waited most
    // "내 차례": 사람을 기다리는 것의 모든 프로젝트 합. 0이면 숨김. 가장 많이 기다리는 프로젝트로 간다
    // open a tab of the team page for the selected project (the one with most waiting only when the selected one has none)
    // 선택한 프로젝트의 팀 화면 탭을 연다 (선택한 프로젝트에 없을 때만 가장 많이 기다리는 곳)
    const openTab = (tab, w, key, here) => {
      const best = w.slice().sort((a, b) => b[key] - a[key])[0], cur = hmProject.get(), p = here ? { name: cur.name, ssh: cur.ssh } : { name: best.name, ssh: best.ssh || '' };
      hmProject.set(p.name, p.ssh);
      if (!location.pathname.startsWith('/team')) location.href = '/team?project=' + encodeURIComponent(p.name) + (p.ssh ? '&ssh=' + encodeURIComponent(p.ssh) : '') + '#' + tab;
      else if (location.hash === '#' + tab) dispatchEvent(new HashChangeEvent('hashchange'));
      else location.hash = tab;
    };
    const turn = document.createElement('button'); turn.type = 'button'; turn.className = 'hm-turnbtn'; turn.hidden = true;
    const drawTurn = () => {
      let list = [];
      try { list = JSON.parse(localStorage.getItem('hm-projects') || '[]'); } catch (e) { /* none yet / 아직 없다 */ }
      const w = list.filter(x => +x.turn > 0), n = w.reduce((a, x) => a + +x.turn, 0);
      turn.hidden = !n;
      const tl = nav && nav.querySelector('a[href^="/team"]');
      if (tl) { let nb = tl.querySelector('.nb:not(.blue)'); if (!nb) { nb = document.createElement('b'); nb.className = 'nb'; tl.append(nb); } nb.textContent = n || ''; nb.hidden = !n; }
      if (!n) return;
      const cur = hmProject.get(), here = list.filter(x => x.name === cur.name && (x.ssh || '') === cur.ssh).reduce((a, x) => a + +x.turn, 0);
      turn.textContent = ''; const c = document.createElement('b'); c.className = 'c'; c.textContent = n;
      const t = document.createElement('span'); t.className = 't'; const tb = document.createElement('b'); tb.textContent = tr('내 차례', 'My turn');
      const ts = document.createElement('span'); ts.textContent = tr(`여기 ${here} · 다른 곳 ${n - here}`, `${here} here · ${n - here} elsewhere`); t.append(tb, ts); turn.append(c, t);
      turn.title = w.map(x => x.name + ' ' + x.turn).join(' \u00b7 ');
      turn.onclick = () => openTab('turn', w, 'turn', here);
    };
    // "answers": what roles answered to what the person asked, under My turn while any is open (TA9); the narrow bar's
    // Team gets it as a second, blue badge / "내 질문의 답": 열린 답이 있을 때만 내 차례 밑에. 좁은 화면의 팀에는 파란 두 번째 숫자
    const ans = document.createElement('button'); ans.type = 'button'; ans.className = 'hm-turnbtn ans'; ans.hidden = true;
    const drawAns = () => {
      let list = [];
      try { list = JSON.parse(localStorage.getItem('hm-projects') || '[]'); } catch (e) { /* none yet / 아직 없다 */ }
      const w = list.filter(x => +x.ans > 0), n = w.reduce((a, x) => a + +x.ans, 0);
      ans.hidden = !n;
      const tl = nav && nav.querySelector('a[href^="/team"]');
      if (tl) { let nb = tl.querySelector('.nb.blue'); if (!nb) { nb = document.createElement('b'); nb.className = 'nb blue'; tl.append(nb); } nb.textContent = n || ''; nb.hidden = !n; }
      if (!n) return;
      const cur = hmProject.get(), here = list.filter(x => x.name === cur.name && (x.ssh || '') === cur.ssh).reduce((a, x) => a + +x.ans, 0);
      ans.textContent = ''; const c = document.createElement('b'); c.className = 'c'; c.textContent = n;
      const t = document.createElement('span'); t.className = 't'; const tb = document.createElement('b'); tb.textContent = tr('채팅', 'Chat');
      const ts = document.createElement('span'); ts.textContent = tr(`여기 ${here} · 다른 곳 ${n - here}`, `${here} here · ${n - here} elsewhere`); t.append(tb, ts); ans.append(c, t);
      ans.title = w.map(x => x.name + ' ' + x.ans).join(' \u00b7 ');
      ans.onclick = () => openTab('answers', w, 'ans', here);
    };
    rail.append(turn, ans); drawTurn(); drawAns(); addEventListener('hm-projects', () => { drawTurn(); drawAns(); }); hmProject.onchange(() => { drawTurn(); drawAns(); });
    if (nav) rail.append(nav);
    rail.append(foot);
    // narrow screens: "more" in the bottom bar opens what the rail has and the bar does not (extensions, colours, text size,
    // find) and the team's stop, as a list upward / 좁은 화면: 아래 막대의 "더보기" 는 막대에는 있고 아래 막대에는 없는 것과 팀 멈추기를 위로 펼친다
    if (nav) {
      const more = document.createElement('button'); more.type = 'button'; more.className = 'more';
      const sheet = document.createElement('div'); sheet.className = 'hm-more'; sheet.hidden = true; sheet.setAttribute('role', 'dialog');
      const close = () => { if (sheet.hidden) return; sheet.hidden = true; more.setAttribute('aria-expanded', 'false'); rail.append(foot); };
      const open = () => {
        sheet.textContent = '';
        const exts = [...nav.querySelectorAll('[data-ext]')];
        if (exts.length) { const h = document.createElement('div'); h.className = 'mh'; h.textContent = tr('확장', 'Extensions'); sheet.append(h); exts.forEach(a => sheet.append(a.cloneNode(true))); }
        sheet.append(foot);
        const find = document.createElement('button'); find.type = 'button'; find.className = 'mrow'; find.textContent = tr('찾기', 'Find'); find.onclick = () => { close(); palette(true); }; sheet.append(find);
        const act = document.querySelector('#topact');
        if (act && act.children.length) { const w = document.createElement('div'); w.className = 'mact'; [...act.children].forEach(b => w.append(b.cloneNode(true))); w.onclick = close; sheet.append(w); }
        sheet.hidden = false; more.setAttribute('aria-expanded', 'true');
      };
      const label = () => { more.textContent = tr('더보기', 'More'); more.setAttribute('aria-label', more.textContent); sheet.setAttribute('aria-label', more.textContent); };
      label(); addEventListener('hm-lang', label); more.setAttribute('aria-expanded', 'false');
      more.onclick = () => sheet.hidden ? open() : close();
      document.addEventListener('mousedown', e => { if (!sheet.hidden && !sheet.contains(e.target) && e.target !== more) close(); }, true);
      addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
      addEventListener('resize', () => { if (innerWidth > 767) close(); });
      nav.append(more); document.body.append(sheet);
    }
    // the project, large: the choice is in the picker, and it should be plain which project every page is about (not on an
    // extension's page: some are not about a project) / 프로젝트를 크게: 고르는 곳은 고르개지만, 모든 페이지가 어느 프로젝트의 것인지 분명해야 한다 (확장 페이지는 제외: 프로젝트와 무관한 것도 있다)
    const pbar = document.createElement('div'); pbar.className = 'projbar'; pbar.hidden = location.pathname.startsWith('/x/');
    const drawProj = () => {
      const cur = hmProject.get(); let list = [];
      try { list = JSON.parse(localStorage.getItem('hm-projects') || '[]'); } catch (e) { /* none yet / 아직 없다 */ }
      const p = list.find(x => x.name === cur.name && (x.ssh || '') === cur.ssh) || { name: cur.name, marks: [] };
      pbar.textContent = '';
      if (!p.name) return;
      const h = document.createElement('div'); h.className = 'pname'; h.textContent = (p.mac ? '\u21c4 ' + p.mac + ' \u00b7 ' : '') + p.name; pbar.append(h);
      if (globalThis.hmProject && hmProject.menuOn) hmProject.menuOn(h, () => p);
      for (const m of p.marks || []) { const c = document.createElement('span'); c.className = 'hm-chip'; c.textContent = m; pbar.append(c); }
    };
    drawProj(); hmProject.onchange(drawProj); addEventListener('hm-projects', drawProj);
    const content = document.createElement('div'); content.className = 'content'; const top = document.createElement('div'); top.className = 'toprow'; top.append(pbar, strip); content.append(top);
    for (const n of [...document.body.childNodes]) if (n !== head && !(n.nodeType === 1 && n.tagName === 'SCRIPT')) content.append(n);
    // the header (the project's name, the page's title and tabs) stays on top while the page scrolls, and gets smaller once it
    // has. A spacer after it grows by what the header loses, over the same time, so the page does not jump
    // 헤더 (프로젝트 이름, 페이지 제목과 탭) 는 스크롤해도 위에 남고, 스크롤하면 작아진다. 뒤의 빈 칸이 헤더가 잃는 만큼 같은 시간 동안 늘어나서 페이지가 뛰지 않는다
    const hdr = document.createElement('div'); hdr.className = 'hdr';
    const pad = document.createElement('div'); pad.className = 'hdrpad';
    hdr.append(top);
    // deadlines of this project, soonest first, counted down here: nothing shown when there are none (local team only)
    // 이 프로젝트의 마감, 가까운 순. 카운트다운은 여기서 센다. 없으면 보이지 않는다 (이 컴퓨터의 팀만)
    const dl = document.createElement('div'); dl.className = 'dlrow'; dl.hidden = true; hdr.append(dl);
    const tl = content.querySelector('.titlerow'); if (tl) hdr.append(tl);
    let dlItems = [];
    const dlDraw = () => {
      const now = Date.now() / 1000, show = dlItems.filter(x => x.at + 3600 > now).slice(0, 3);
      dl.textContent = ''; dl.hidden = !show.length;
      for (const x of show) {
        const s = Math.round(x.at - now), a = Math.abs(s), m = Math.floor(a / 60), left = s < 0 ? tr('지남', 'past') : tr('남음', 'left');
        const t = m >= 1440 ? Math.floor(m / 1440) + tr('일', 'd') + ' ' + Math.floor(m % 1440 / 60) + tr('시간', 'h') : m >= 60 ? Math.floor(m / 60) + tr('시간', 'h') + ' ' + (m % 60) + tr('분', 'm') : m + tr('분', 'm');
        const d = new Date(x.at * 1000), p2 = n => String(n).padStart(2, '0'), td = new Date();
        const clock = (d.toDateString() === td.toDateString() ? '' : p2(d.getMonth() + 1) + '-' + p2(d.getDate()) + ' ') + p2(d.getHours()) + ':' + p2(d.getMinutes());
        const c = document.createElement('span'); c.className = 'dl' + (s < 0 ? ' over' : s < 3600 ? ' soon' : '');
        c.textContent = clock + ' ' + x.what + ' \u00b7 ' + t + ' ' + left; dl.append(c);
      }
    };
    const dlLoad = async () => {
      const cur = hmProject.get(), shellMode = new URLSearchParams(location.search).get('shell') === '1' || window.name === 'hm-shell';
      if (shellMode || !cur.name || cur.ssh || location.pathname.startsWith('/x/')) { dlItems = []; return dlDraw(); }
      try { const r = await (await fetch('/team/deadlines?project=' + encodeURIComponent(cur.name), { cache: 'no-store' })).json(); dlItems = r.ok ? r.items : []; } catch (e) { return; }
      dlDraw();
    };
    dlLoad(); setInterval(dlLoad, 30000); setInterval(dlDraw, 15000); hmProject.onchange(dlLoad);
    content.insertBefore(pad, content.firstChild); content.insertBefore(hdr, pad);
    let small = false, fullH = 0, settle = 0;
    // the spacer is what the header lost against its full height, followed on every size change (the header's change is animated)
    // 빈 칸은 헤더가 원래 높이보다 잃은 만큼. 크기가 바뀔 때마다 따라간다 (헤더의 변화는 애니메이션이다)
    const follow = () => {
      const h = hdr.offsetHeight;
      if (!small && Date.now() > settle) fullH = h;       // at rest and full size: this is the full height / 가만히 있고 원래 크기: 이것이 원래 높이
      if (!fullH) fullH = h;
      pad.style.height = Math.max(0, fullH - h) + 'px';
    };
    const onScroll = () => {
      const y = window.scrollY, now = small ? y > 4 : y > 28;       // a gap between on and off, so it does not flutter at the edge / 켜짐과 꺼짐 사이 간격: 경계에서 떨지 않게
      if (now !== small) { small = now; settle = Date.now() + 400; root.classList.toggle('hm-scrolled', small); setTimeout(follow, 420);
        // the spacer follows the header frame by frame while it animates, so the page height never steps (the page end flipped by a few px)
        // 헤더가 움직이는 동안 빈 칸이 매 프레임 따라간다: 페이지 높이가 계단지지 않는다
        const tick = () => { follow(); if (Date.now() < settle + 60) requestAnimationFrame(tick); }; requestAnimationFrame(tick); }
    };
    addEventListener('scroll', onScroll, { passive: true });
    new ResizeObserver(follow).observe(hdr);
    setTimeout(follow, 0); onScroll();
    const shell = document.createElement('div'); shell.className = 'hm-frame'; shell.append(rail, content);
    document.body.prepend(shell);
    head.hidden = true;        // stays in the page: its script measures it / 페이지 안에 남는다: 스크립트가 잰다
    if (picker) hmProject.enhance(picker.querySelector('select'));
    // a bar on top (themes B, C, G) sheds words step by step when its parts do not fit, never overflows: what fits
    // depends on the extensions, the counts and the language, not on the window alone
    const fit = () => {
      const top = innerWidth >= 768 && getComputedStyle(rail).flexDirection === 'row';
      let i = 0; rail.removeAttribute('data-fit');
      while (top && i < 2 && rail.scrollWidth > rail.clientWidth + 1) rail.dataset.fit = ++i;
      // icons only: the word as a tooltip (only titles this set are taken back)
      if (nav) for (const a of nav.querySelectorAll(':scope > a')) {
        if (rail.dataset.fit === '2' && (!a.title || a.dataset.fitTitle)) { a.title = a.textContent.trim(); a.dataset.fitTitle = 1; }
        else if (rail.dataset.fit !== '2' && a.dataset.fitTitle) { a.removeAttribute('title'); delete a.dataset.fitTitle; }
      }
    };
    new ResizeObserver(fit).observe(rail);
    new MutationObserver(fit).observe(rail, { childList: true, subtree: true, characterData: true });
    addEventListener('hm-theme', fit); addEventListener('hm-scale', fit);
    show();
  }

  // ── text boxes: every <textarea> grows with its text (no scrollbars, no corner handle) up to 45% of the window, then scrolls
  // (the role's prompt file, a long editor, keeps its own size: class "prompt") / 글상자: 모든 <textarea> 가 글을 따라 자란다 (스크롤바와 모서리
  // 조절 없음). 창의 45% 까지, 그 넘으면 스크롤. (역할 지시문 같은 긴 편집기는 자기 크기: class "prompt")
  const grow = t => {
    if (!t.isConnected || t.classList.contains('prompt')) return;
    t.style.height = 'auto';
    const z = (globalThis.hmScale && !root.classList.contains('hm-ext') ? hmScale.get() : 1) || 1;
    // an empty box is as tall as its wrapped placeholder (WebKit leaves the placeholder out of scrollHeight)
    const ph = !t.value && t.placeholder; if (ph) t.value = t.placeholder;
    const sh = t.scrollHeight; if (ph) t.value = '';
    const max = Math.round(innerHeight * 0.45 / z), h = sh + (t.offsetHeight - t.clientHeight);
    t.style.height = Math.min(h, max) + 'px';
    t.style.overflowY = h > max ? 'auto' : 'hidden';
  };
  const growAll = () => document.querySelectorAll('textarea').forEach(grow);
  document.addEventListener('input', e => { if (e.target.matches && e.target.matches('textarea')) grow(e.target); });
  addEventListener('resize', growAll); addEventListener('hm-scale', () => setTimeout(growAll, 50));
  new MutationObserver(ms => { for (const m of ms) for (const n of m.addedNodes) if (n.nodeType === 1) { if (n.matches('textarea')) grow(n); else n.querySelectorAll && n.querySelectorAll('textarea').forEach(grow); } })
    .observe(document.documentElement, { childList: true, subtree: true });
  setTimeout(growAll, 0);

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

  // ── text size: a small menu from the "Aa" button; the choice is hmScale's (share/office/scale.js) / 글자 크기: "Aa" 단추의 작은 메뉴. 선택은 hmScale 의 것
  function sizeMenu(btn) {
    const old = document.querySelector('.hm-fsmenu'); if (old) { old.remove(); return; }
    const names = [[0.9, '작게', 'Small'], [1, '보통', 'Normal'], [1.12, '크게', 'Large'], [1.25, '더 크게', 'Larger'], [1.4, '가장 크게', 'Largest']];
    const m = document.createElement('div'); m.className = 'hm-fsmenu'; m.setAttribute('role', 'menu');
    const skins = { a: ['종이와 먹', 'Paper and ink'], b: ['관제실', 'Control room'], c: ['대시보드', 'Dashboard'], d: ['벌집', 'Hive'], g: ['칸반', 'Kanban'] };
    const draw = () => { m.innerHTML = `<div class="hm-fsh">${tr('글자 크기', 'Text size')}</div>` + names.map(([v, ko, en]) => `<button type="button" role="menuitemradio" aria-checked="${hmScale.get() === v}" data-v="${v}"><span>${tr(ko, en)}</span><i>${Math.round(v * 100)}%</i></button>`).join('')
      + `<div class="hm-fsh">${tr('테마', 'Theme')}</div>` + hmTheme.SKINS.map(k => `<button type="button" role="menuitemradio" aria-checked="${hmTheme.skin() === k}" data-k="${k}"><span>${tr(...skins[k])}</span><i>${k.toUpperCase()}</i></button>`).join(''); };
    draw(); document.body.append(m); hmScale.dress(m);
    const r = btn.getBoundingClientRect(), z = hmScale.get();
    // below the button when it sits in a top bar, above it in a bottom one; kept inside the window / 위 막대의 단추면 아래로, 아래 막대면 위로. 창 안에 둔다
    const w = m.offsetWidth || 190;
    m.style.left = Math.max(8, Math.min(r.left / z, innerWidth / z - w - 8)) + 'px';
    if (r.top < innerHeight / 2) m.style.top = (r.bottom / z + 6) + 'px'; else m.style.bottom = Math.max(8, (innerHeight - r.top) / z + 6) + 'px';
    m.onclick = e => { const b = e.target.closest('[data-v]'), k = e.target.closest('[data-k]'); if (b) { hmScale.set(+b.dataset.v); m.remove(); } else if (k) { hmTheme.setSkin(k.dataset.k); draw(); } };
    const away = e => { if (!m.contains(e.target) && e.target !== btn) { m.remove(); document.removeEventListener('mousedown', away, true); } };
    document.addEventListener('mousedown', away, true);
    addEventListener('keydown', e => { if (e.key === 'Escape') m.remove(); }, { once: true });
  }

  // --hdrh: the height of the sticky header, so sticky things beside the page sit under it / 붙어 있는 머리글 높이. 옆에 붙는 것들이 그 밑에 놓이게
  addEventListener('DOMContentLoaded', () => {
    const h = document.querySelector('.hdr'); if (!h || !globalThis.ResizeObserver) return;
    new ResizeObserver(() => document.documentElement.style.setProperty('--hdrh', h.offsetHeight + 'px')).observe(h);
  });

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
    document.body.append(box); hmScale.dress(box);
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
  let gAt = 0; const GO = { t: '/team', d: '/artifacts', o: '/' };
  addEventListener('keydown', e => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test((e.target.tagName || '')) || e.target.isContentEditable;
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); palette(!box); }
    else if (e.key === '/' && !typing && !box) { e.preventDefault(); palette(true); }
    else if (!typing && !box && !e.metaKey && !e.ctrlKey && !e.altKey && e.key.length === 1) {
      // "G" then T / D / O within 1.5 s: go to Team / Docs / Office / "G" 다음 T / D / O (1.5초 안): 팀 / 문서 / 본부
      const k = e.key.toLowerCase();
      if (gAt && Date.now() - gAt < 1500 && GO[k]) { gAt = 0; e.preventDefault(); location.href = GO[k]; }
      else gAt = k === 'g' ? Date.now() : 0;
    }
  });

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build); else build();
})();
