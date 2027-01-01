// Monitor 안 Storage 요약·상세: 같은 repo-size.py 스캔 결과를 /api/repo-size로 받아 드릴다운한다.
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
document.getElementById('orb').classList.toggle('on', orb);
document.getElementById('rain').classList.toggle('on', rain);
reset();

// 서비스 제어 데이터만 유지한다. 표시는 TUI 페이지(services/ssh/tasks/agents)가 맡는다.
let tuiServices = [], tuiSel = 0, tuiAuth = false;
const monPending = {};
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
  if (view !== 'main' && view !== 'services') return;
  try {
    const r = await fetch('/api/status');
    if (!r.ok) throw new Error(r.status);
    const d = await r.json();
    tuiServices = d.services || []; tuiAuth = !!d.authenticated;
    if (tuiSel >= tuiServices.length) tuiSel = Math.max(0, tuiServices.length - 1);
    monLoaded = true;
    hideLoading();
    if (view === 'main') { refreshStorageSummary(); if (repoOpen) refreshRepo(false); }
  } catch (e) { /* 첫 로딩 중에는 중앙 로딩 배너를 유지한다 */ }
}
setInterval(() => { if (!document.hidden) refreshMonitor(); }, 5000);
