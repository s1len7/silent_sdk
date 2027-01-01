// Monitor 안 Storage 요약·상세: 같은 core_repo_size.py 스캔 결과를 /api/repo-size로 받아 드릴다운한다.
let repoRel = '', repoGit = false, repoSort = 'size', repoTimer = null, repoSummaryTimer = null;
function repoQs(rescan) {
  const q = new URLSearchParams({ rel: repoRel, git: repoGit ? '1' : '0', sort: repoSort });
  if (rescan) q.set('rescan', '1');
  if (token) q.set('t', token);
  return q;
}
async function refreshRepo(rescan) {
  if (view !== 'main' || !repoOpen) return;
  try {
    const r = await fetch('/api/repo-size?' + repoQs(rescan));
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || r.status);
    renderRepo(d);
  } catch (e) {
    document.getElementById('repoList').textContent = '연결 실패: ' + e.message;
  }
}
function renderRepo(d) {
  if (repoTimer) { clearTimeout(repoTimer); repoTimer = null; }
  const list = document.getElementById('repoList');
  document.getElementById('repoPath').textContent = d.repo + ':/' + (d.rel || '');
  document.getElementById('repoInfo').textContent =
    '현재 ' + d.total_pretty + ' · 전체 ' + d.repo_total_pretty + ' · .git ' + d.git_pretty +
    (d.include_git ? ' 포함' : ' 별도') + (d.error ? ' · 오류: ' + d.error : '');
  const gitBtn = document.getElementById('repoGit');
  gitBtn.textContent = '.git ' + (d.include_git ? '포함' : '별도');
  gitBtn.classList.toggle('on', d.include_git);
  document.getElementById('repoSort').textContent = '정렬: ' + (d.sort_by === 'name' ? '이름' : '크기');
  document.getElementById('repoUp').disabled = !d.rel;
  document.getElementById('repoMsg').textContent = d.error ? '오류: ' + d.error : (d.scanning ? '스캔 중…' : '');
  list.innerHTML = '';
  if (!d.entries.length) {
    list.textContent = d.scanning ? '스캔 중…' : '표시할 항목 없음';
  }
  for (const en of d.entries) {
    const row = document.createElement('div');
    row.className = 'rrow' + (en.dir ? ' dir' : '');
    const nm = document.createElement('span');
    nm.className = 'rname';
    nm.textContent = (en.dir ? '▸ ' : '  ') + en.name + (en.dir ? '/' : '');
    const bar = document.createElement('span');
    bar.className = 'rbar';
    const filled = Math.round((en.ratio || 0) / 100 * 12);
    bar.textContent = '█'.repeat(filled) + '░'.repeat(Math.max(0, 12 - filled));
    const sz = document.createElement('span');
    sz.className = 'rsize';
    sz.textContent = en.pretty;
    const pc = document.createElement('span');
    pc.className = 'rpct';
    pc.textContent = (en.ratio || 0).toFixed(1) + '%';
    row.append(nm, bar, sz, pc);
    if (en.dir) row.onclick = () => {
      repoRel = d.rel ? d.rel + '/' + en.name : en.name;
      refreshRepo(false);
    };
    list.appendChild(row);
  }
  if (d.scanning) repoTimer = setTimeout(() => refreshRepo(false), 400);
}
document.getElementById('repoUp').onclick = () => {
  const parts = repoRel ? repoRel.split('/') : [];
  parts.pop();
  repoRel = parts.join('/');
  refreshRepo(false);
};
document.getElementById('repoGit').onclick = () => { repoGit = !repoGit; refreshRepo(false); };
document.getElementById('repoSort').onclick = () => {
  repoSort = repoSort === 'name' ? 'size' : 'name';
  refreshRepo(false);
};
document.getElementById('repoRescan').onclick = () => refreshRepo(true);
async function refreshStorageSummary() {
  if (view !== 'main') return;
  if (repoSummaryTimer) { clearTimeout(repoSummaryTimer); repoSummaryTimer = null; }
  try {
    const q = new URLSearchParams({ rel: '', git: '0', sort: 'size' });
    if (token) q.set('t', token);
    const r = await fetch('/api/repo-size?' + q);
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || r.status);
    document.getElementById('storageInfo').textContent = d.scanning
      ? (d.repo + ' 스캔 중…')
      : (d.repo + ' · ' + (d.repo_total_pretty || '-') + ' · .git ' + (d.git_pretty || '-'));
    document.getElementById('storageOpen').textContent = repoOpen ? '접기' : '상세';
    if (d.scanning) repoSummaryTimer = setTimeout(refreshStorageSummary, 700);
  } catch (e) {
    document.getElementById('storageInfo').textContent = '연결 실패';
  }
}
function setRepoOpen(open) {
  repoOpen = !!open;
  const el = document.getElementById('repo');
  el.style.display = (view === 'main' && repoOpen) ? 'block' : 'none';
  document.getElementById('storageOpen').textContent = repoOpen ? '접기' : '상세';
  if (view === 'main' && repoOpen) refreshRepo(false);
  if (view === 'main') refreshStorageSummary();
}
function toggleStorage() { setRepoOpen(!repoOpen); }
document.getElementById('storageSummary').onclick = (e) => {
  const id = e.target && e.target.id;
  if (id === 'storageOpen' || id === 'storageInfo' || id === 'storageSummary' || (e.target && e.target.className === 'suname')) toggleStorage();
};

document.querySelectorAll('[data-view]').forEach(x => x.classList.toggle('on', x.dataset.view === view));
document.getElementById('rain').classList.toggle('on', rain);
reset();

// 서비스 제어 데이터만 유지한다. 표시는 TUI 페이지(services/ssh/tasks/agents)가 맡는다.
const monPending = {};
// 서버 tui_pages.page_items와 같은 순서의 선택 항목 목록(services는 샌드박스가 맨 끝).
function pageItems(v) {
  const st = tuiStatus || {};
  if (v === 'services') {
    const items = (st.services || []).slice();
    if (st.sandbox && st.sandbox.name) items.push(st.sandbox);
    return items;
  }
  if (v === 'ssh') return ((st.ssh || {}).devices || []).slice();
  if (v === 'tasks') return ((st.overview || {}).tasks || []).slice();
  if (v === 'agents') return ((st.overview || {}).processes || []).slice();
  if (v === 'reason') return (((st.reason || {}).members) || []).slice();
  if (v === 'scrcpy') return ((st.scrcpy || {}).devices || []).slice();
  return [];
}
// 화면에 그려진 프레임의 항목 수(pageMeta)를 우선 쓰고, 없을 때만 /api/status 목록을 본다.
function pageCount() {
  const meta = pageMeta && pageMeta.view === view ? pageMeta : null;
  return meta ? meta.count : pageItems(view).length;
}
// 서버 render_page_frame이 sel을 항목 수 안으로 자르듯 pageSel도 같은 범위로 맞춘다.
function clampPageSel() {
  const n = pageCount();
  pageSel = n ? Math.max(0, Math.min(pageSel, n - 1)) : 0;
  return pageSel;
}
function pageStep(step) {
  const n = pageCount();
  if (!n) { pageSel = 0; return; }
  pageSel = Math.max(0, Math.min(pageSel + step, n - 1));
}
// Enter는 화면에 그려진 프레임과 같은 스냅샷에서 강조된 항목 하나에만 동작한다(샌드박스는 실행만).
function pageEnter() {
  if (!PAGE_VIEWS.includes(view)) return;
  clampPageSel();
  if (view === 'scrcpy') { pageScrcpyKey('enter'); return; }
  const meta = pageMeta && pageMeta.view === view ? pageMeta : null;
  const sv = (meta && meta.item) || pageItems(view)[pageSel];
  if (!sv) return;
  if (view === 'services') {
    if (!tuiAuth) { msg.textContent = '인증 필요: Settings 탭에서 로그인'; return; }
    if (sv.sandbox) { monAct(sv.name, 'start'); return; }
    if (!sv.alive || confirm(sv.name + ' 끌까요?')) monAct(sv.name, sv.alive ? 'stop' : 'start');
    return;
  }
  if (view === 'ssh') msg.textContent = sv.name + ': SSH ' + (sv.ok ? '연결됨' : '실패');
  else if (view === 'tasks') msg.textContent = sv.name + ': ' + (sv.state || '');
  else if (view === 'reason') {
    const parts = [];
    if (sv.status) parts.push(String(sv.status));
    else if (sv.online === true) parts.push('온라인');
    else if (sv.online === false) parts.push('오프라인');
    if (sv.unreachable !== undefined && sv.unreachable !== null) parts.push('unreachable ' + sv.unreachable);
    if (sv.tier) parts.push(String(sv.tier));
    msg.textContent = sv.name + ': ' + (parts.join(' · ') || '-');
  }
  else msg.textContent = sv.name + ': PID ' + (sv.pid == null ? '' : sv.pid);
}
// scrcpy 페이지 키는 서버 /api/page/action으로 넘겨 공용 tui_pages.handle_page_key가
// 대상을 정하게 한다(웹에 연결 로직을 따로 두지 않는다).
async function pageScrcpyKey(key) {
  if (view !== 'scrcpy') return;
  try {
    const r = await fetch('/api/page/action' + (token ? '?t=' + encodeURIComponent(token) : ''), {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ view: 'scrcpy', key, sel: clampPageSel(), checked: Array.from(scrcpyChecked) }),
    });
    const d = await r.json();
    if (!r.ok) { msg.textContent = d.error || ('동작 실패: ' + r.status); return; }
    if (d.action === 'mark' && d.serial) {
      if (d.checked) scrcpyChecked.add(d.serial); else scrcpyChecked.delete(d.serial);
      reset();
    }
    msg.textContent = d.message || '완료';
    if (d.action === 'refresh' || d.action === 'connect' || d.action === 'connect_all') setTimeout(reset, 600);
  } catch (e) { msg.textContent = '연결 실패'; }
}
async function monAct(name, action) {
  monPending[name] = action;
  try {
    const r = await fetch('/api/' + action, { method: 'POST',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name }) });
    const d = await r.json();
    msg.textContent = r.ok ? name + ' 완료' : name + ' 실패: ' + (d.error || r.status);
  } catch (e) { msg.textContent = '연결 실패'; }
  delete monPending[name]; setTimeout(refreshMonitor, 1200);
}
async function refreshMonitor() {
  if (view !== 'main' && !PAGE_VIEWS.includes(view)) return;
  try {
    const r = await fetch('/api/status');
    if (!r.ok) throw new Error(r.status);
    const d = await r.json();
    tuiStatus = d; tuiAuth = !!d.authenticated;
    if (PAGE_VIEWS.includes(view)) clampPageSel();
    monLoaded = true;
    hideLoading();
    if (view === 'main') { refreshStorageSummary(); if (repoOpen) refreshRepo(false); }
  } catch (e) { /* 첫 로딩 중에는 중앙 로딩 배너를 유지한다 */ }
}
setInterval(() => { if (!document.hidden) refreshMonitor(); }, 5000);
