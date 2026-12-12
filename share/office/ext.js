// An entry in the office's nav (Office, Team, Docs) for each installed extension that gives a page of its own
// (bin/hivemux-office: /ext/list, bin/hivemux_ext.py: offices). Every office page loads it; with no such extension the
// nav stays as it is. The list is asked again a few times while it is empty: the server asks the extensions only once
// a page is open, so the first answer can come late.
// 자기 페이지를 주는 설치된 확장마다 사무실 메뉴 (사무실, 팀, 문서) 에 하나씩 (bin/hivemux-office: /ext/list,
// bin/hivemux_ext.py: offices). 사무실 페이지가 모두 읽는다. 그런 확장이 없으면 메뉴는 그대로다. 목록이 비어 있으면 몇 번
// 더 묻는다: 서버는 페이지가 열려야 확장에 묻기 시작하므로 첫 답이 늦을 수 있다.
'use strict';
(() => {
  const here = (location.pathname.match(/^\/x\/([a-z][a-z0-9-]*)$/) || [])[1];
  let tries = 0;
  async function add() {
    let pages = [];
    try { pages = (await (await fetch('/ext/list', { cache: 'no-store' })).json()).pages || []; } catch (e) { /* again below / 아래에서 다시 */ }
    const nav = document.querySelector('nav.seg.nav');
    if (!nav) return;
    for (const p of pages) {
      if (!/^[a-z][a-z0-9-]*$/.test(p.name) || nav.querySelector(`[data-ext="${p.name}"]`)) continue;
      const a = document.createElement('a');
      a.href = '/x/' + p.name; a.dataset.ext = p.name; a.textContent = p.label;
      if (p.name === here) a.setAttribute('aria-current', 'page');
      nav.append(a);
    }
    if (!pages.length && ++tries < 4) setTimeout(add, 4000);
  }
  add();
})();
