// The office's colours, one choice for every office page: like the Mac (auto), light or dark. Kept in the pages'
// shared settings (localStorage 'office-settings', key theme), so every page of the office follows a change at once,
// open ones too. Loaded first in each page's head, so nothing is drawn in the other colours. The office's settings
// panel has the choice; the other pages get a small button in their top bar that goes round auto, light and dark.
// An extension's page is told which in its message (dark).
// 사무실 색. 모든 사무실 페이지에 하나: Mac 따라 (auto), 밝게, 어둡게. 페이지들이 함께 쓰는 설정 (localStorage
// 'office-settings' 의 theme) 에 두어, 바꾸면 열린 페이지까지 모두 바로 따른다. 페이지 head 에서 맨 먼저 읽어 다른
// 색으로 그려지는 일이 없다. 사무실 설정판에 고르는 곳이 있고, 다른 페이지는 위 막대에 Mac 따라, 밝게, 어둡게를
// 돌아가며 고르는 작은 단추가 생긴다. 확장의 페이지는 메시지 (dark) 로 전해 받는다.
'use strict';
(() => {
  const KEY = 'office-settings', THEMES = ['auto', 'light', 'dark'], root = document.documentElement;
  const mq = matchMedia('(prefers-color-scheme: dark)');
  const read = () => { try { return JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) { return {}; } };
  const get = () => (THEMES.includes(read().theme) ? read().theme : 'auto');
  // the skin (A paper and ink, B control room, C dashboard, D hive, G kanban): colours, corners, type (skins.css); B is dark only
  // 테마 (A 종이와 먹, B 관제실, C 대시보드, D 벌집, G 칸반): 색, 모서리, 글자 (skins.css). B 는 어두운 쪽만
  const SKINS = ['a', 'b', 'c', 'd', 'g'];
  const skin = () => (SKINS.includes(read().skin) ? read().skin : 'a');
  const dark = () => skin() === 'b' || get() === 'dark' || (get() === 'auto' && mq.matches);
  let btn = null;
  const label = t => {
    const L = root.lang || 'ko', words = { auto: ['Mac 따라', 'Like the Mac'], light: ['밝게', 'Light'], dark: ['어둡게', 'Dark'] };
    const tr = (ko, en) => (globalThis.hmTr ? globalThis.hmTr(L, ko, en) : L === 'ko' ? ko : en);   // share/office/i18n.js
    return [tr(...words[t]), tr('화면 색', 'Colours')];
  };
  const ICON = { auto: '<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor"/>',
    light: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    dark: '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>' };
  const drawBtn = () => {
    if (!btn) return;
    const t = get(), [w, what] = label(t);
    btn.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${ICON[t]}</svg>`;
    btn.title = `${what}: ${w}`; btn.setAttribute('aria-label', `${what}: ${w}`);
  };
  const apply = () => {
    const t = get();
    if (t === 'auto') delete root.dataset.theme; else root.dataset.theme = t;
    root.dataset.skin = skin(); root.dataset.mode = dark() ? 'dark' : 'light';
    drawBtn();
    dispatchEvent(new Event('hm-theme'));
  };
  const set = t => {
    const s = read(); s.theme = THEMES.includes(t) ? t : 'auto';
    try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* private window: this page only / 사생활 보호 창: 이 페이지만 */ }
    apply();
  };
  const setSkin = k => {
    const s = read(); s.skin = SKINS.includes(k) ? k : 'a';
    try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* this page only / 이 페이지만 */ }
    apply();
  };
  globalThis.hmTheme = { get, set, dark, skin, setSkin, SKINS };
  { const q = new URLSearchParams(location.search).get('skin'); if (SKINS.includes(q) && q !== skin()) setSkin(q); }   // ?skin=g, to look at one / 하나 보려고
  apply();
  addEventListener('storage', e => { if (e.key === KEY) apply(); });   // another office page changed it / 다른 사무실 페이지가 바꿨다
  mq.addEventListener('change', apply);
  // the button, in a top bar that does not have the choice elsewhere (data-theme-here: the office's own settings)
  // 단추. 다른 곳에 고르는 곳이 없는 위 막대에 (data-theme-here: 사무실은 자기 설정판에 있다)
  document.addEventListener('DOMContentLoaded', () => {
    const bar = document.querySelector('header.top');
    if (!bar || bar.hasAttribute('data-theme-here')) return;
    const st = document.createElement('style');
    st.textContent = '.hm-theme{margin-left:auto;display:inline-flex;align-items:center;justify-content:center;width:40px;height:40px;border-radius:10px;border:1px solid var(--line);background:var(--panel);color:var(--muted);cursor:pointer;padding:0}'
      + '.hm-theme:hover{color:var(--fg)}.hm-theme svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}';
    document.head.append(st);
    btn = document.createElement('button'); btn.type = 'button'; btn.className = 'hm-theme';
    btn.onclick = () => set(THEMES[(THEMES.indexOf(get()) + 1) % THEMES.length]);
    bar.append(btn); drawBtn();
    addEventListener('hm-lang', drawBtn);
  });
})();
