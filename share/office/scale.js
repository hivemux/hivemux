// The size of the text and the parts in the office's reading pages (Team, Docs, an extension's page; not the bee office), one
// choice for all of them, kept with the other settings (localStorage 'office-settings', key scale) so every page and every open
// window follows at once. Loaded first in each page's head, so nothing is drawn at the other size.
// 사무실의 읽는 화면 (팀, 문서, 확장의 페이지. 벌 사무실은 아님) 의 글자와 부품 크기. 모두에 하나의 선택이고, 다른 설정과 함께
// 둔다 (localStorage 'office-settings' 의 scale). 모든 페이지와 열린 창이 바로 따른다. 페이지 head 에서 맨 먼저 읽어
// 다른 크기로 그려지는 일이 없다.
'use strict';
(() => {
  const KEY = 'office-settings', STEPS = [0.9, 1, 1.12, 1.25, 1.4], root = document.documentElement;
  const read = () => { try { return JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) { return {}; } };
  const get = () => { const v = +read().scale; return STEPS.includes(v) ? v : 1; };
  const apply = () => {
    const v = get();
    root.style.setProperty('--zoom', String(v));
    root.style.zoom = v === 1 ? '' : String(v);
    dispatchEvent(new Event('hm-scale'));
  };
  const set = v => {
    const s = read(); s.scale = STEPS.includes(v) ? v : 1;
    try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* private window: this page only / 사생활 보호 창: 이 페이지만 */ }
    apply();
  };
  globalThis.hmScale = { get, set, STEPS };
  apply();
  addEventListener('storage', e => { if (e.key === KEY) apply(); });
})();
