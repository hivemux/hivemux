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
  // An extension's page is a frame inside ours: zoom on the page around a frame is applied twice by some engines (the window app's
  // too), so there the page itself is not zoomed: the rail is, and the frame is scaled by a transform (design.css, .hm-ext)
  // 확장의 페이지는 우리 페이지 안의 프레임이다: 프레임을 두른 페이지에 zoom 을 주면 어떤 엔진 (창 앱의 것도) 은 두 번 적용한다.
  // 그래서 거기서는 페이지 자체는 zoom 하지 않는다: 막대는 zoom, 프레임은 transform 으로 키운다 (design.css 의 .hm-ext)
  const ext = location.pathname.startsWith('/x/');
  if (ext) root.classList.add('hm-ext');
  const apply = () => {
    const v = get();
    root.style.setProperty('--zoom', String(v));
    root.style.zoom = v === 1 || ext ? '' : String(v);
    dispatchEvent(new Event('hm-scale'));
  };
  const set = v => {
    const s = read(); s.scale = STEPS.includes(v) ? v : 1;
    try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* private window: this page only / 사생활 보호 창: 이 페이지만 */ }
    apply();
  };
  // a popup put on the body: on an extension's page the body is not zoomed, so the popup carries the zoom itself
  // body 에 붙이는 팝업: 확장 페이지에서는 body 가 zoom 되지 않으니 팝업이 직접 zoom 을 갖는다
  const dress = el => { if (ext && get() !== 1) el.style.zoom = String(get()); return el; };
  globalThis.hmScale = { get, set, STEPS, dress };
  apply();
  addEventListener('storage', e => { if (e.key === KEY) apply(); });
})();
