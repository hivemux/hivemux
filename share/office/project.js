// The project the person is working on, one choice for every office page (Team, Docs, an extension's page): picked in
// one, followed by the others. Kept in the pages' shared storage (localStorage 'hm-project': {name, ssh}); a page that
// is open in another tab or window hears the change (storage event) and follows. ssh is the connected computer the
// project lives on, "" for this one.
// 사람이 일하는 프로젝트. 모든 사무실 페이지 (팀, 문서, 확장의 페이지) 에 하나의 선택: 한 곳에서 고르면 다른 곳이 따른다.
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
  const mark = p => (p.marks && p.marks.length ? '  \u25c9 ' + p.marks.join(', ') : '');
  // Fills a <select> with the projects to pick from and keeps it in step with the shared choice; `pick(name, ssh)` is called
  // when the person chooses. 프로젝트를 고르는 <select> 를 채우고 공유된 선택과 맞춘다. 고르면 `pick(name, ssh)` 를 부른다
  const picker = async (sel, pick) => {
    let list = [];
    const draw = () => {
      const cur = get();
      sel.innerHTML = list.map((p, i) => `<option value="${i}"${p.name === cur.name && (p.ssh || '') === cur.ssh ? ' selected' : ''}>${p.mac ? '\u21c4 ' + p.mac + ' \u00b7 ' : ''}${(p.name + mark(p)).replace(/&/g, '&amp;').replace(/</g, '&lt;')}</option>`).join('');
    };
    // the list seen last is drawn at once (no empty box on every page), then the fresh one / 마지막에 본 목록을 바로 그린다 (페이지마다 빈 상자가 보이지 않게). 그다음 새 목록
    try { list = JSON.parse(localStorage.getItem('hm-projects') || '[]'); } catch (e) { list = []; }
    if (list.length) draw();
    try { list = (await (await fetch('/projects', { cache: 'no-store' })).json()).projects || []; } catch (e) { return; }
    try { localStorage.setItem('hm-projects', JSON.stringify(list)); } catch (e) { /* private window / 사생활 보호 창 */ }
    const cur = get();
    if (list.length && !list.some(p => p.name === cur.name && (p.ssh || '') === cur.ssh)) {   // none picked yet, or it closed / 아직 고른 것이 없거나 닫혔다
      const p = list.find(p => p.team) || list[0]; set(p.name, p.ssh || ''); if (pick) pick(p.name, p.ssh || '');
    }
    draw();
    sel.onchange = () => { const p = list[+sel.value]; if (p) set(p.name, p.ssh || ''); };   // onchange below follows / 아래 onchange 가 따른다
    onchange(() => { draw(); if (pick) pick(get().name, get().ssh); });
  };
  globalThis.hmProject = { get, set, onchange, picker, mark };
})();
