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

// Monitor 탭: 미니멀 3단(요약 1줄·상태 점 목록·가벼운 Storage 요약). 선택한 항목만 상세/제어.
let tuiServices = [], tuiSel = 0, tuiAuth = false, monData = null, monRes = null;
const monPending = {};
function monEl(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text != null) el.textContent = text;
  return el;
}
function monRow(dotCls, name, sub, opt) {
  const o = opt || {};
  const row = document.createElement('div');
  row.className = 'mrow' + (o.sel ? ' sel' : '');
  if (o.onclick) row.onclick = o.onclick;
  row.append(monEl('span', 'mdot ' + dotCls));
  const nm = monEl('span', 'mname', name);
  if (sub) nm.append(monEl('div', 'msub', sub));
  row.append(nm);
  if (o.btn) row.append(o.btn);
  return row;
}
function monSummary(data, res) {
  const ssh = data.ssh || {};
  const sv = data.services || [];
  const ok = sv.filter(s => s.alive && (s.port <= 0 || s.portOk)).length;
  const host = ((ssh.devices || [])[0] || {}).name || 'local';
  const parts = [host, 'UP ' + ok + '/' + sv.length];
  if (res) {
    if (res.cpu_pct != null) parts.push('CPU ' + Math.round(res.cpu_pct) + '%');
    if (res.ram_pct != null) parts.push('RAM ' + Math.round(res.ram_pct) + '%');
  }
  parts.push('SSH: ' + (ssh.state || 'none'));
  return parts.join(' · ');
}
function monDetail(sv) {
  const wrap = document.createElement('div');
  wrap.className = 'mdetail';
  const pid = (sv.pids && sv.pids.length) ? ' · PID ' + sv.pids.slice(0, 3).join(',') : '';
  const portInfo = sv.port ? (sv.port + (sv.alive ? (sv.portOk ? ' 응답' : ' 무응답') : '')) : '-';
  const taskInfo = sv.pending ? 'Processing' : (sv.taskState || '-');
  wrap.append(monEl('span', 'msub', '포트 ' + portInfo + ' · 작업 ' + taskInfo + pid));
  const btn = document.createElement('button');
  const pend = monPending[sv.name];
  btn.textContent = pend ? (pend === 'start' ? '켜는 중…' : '끄는 중…') : (sv.alive ? '끄기' : '켜기');
  btn.disabled = !!pend || !sv.task || !tuiAuth;
  btn.onclick = (e) => {
    e.stopPropagation();
    if (!sv.alive || confirm(sv.name + ' 끌까요?')) monAct(sv.name, sv.alive ? 'stop' : 'start');
  };
  wrap.append(btn);
  return wrap;
}
async function monAct(name, action) {
  monPending[name] = action; renderMonitor();
  try {
    const r = await fetch('/api/' + action, { method: 'POST',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name }) });
    const d = await r.json();
    msg.textContent = r.ok ? name + ' 완료' : name + ' 실패: ' + (d.error || r.status);
  } catch (e) { msg.textContent = '연결 실패'; }
  delete monPending[name]; setTimeout(refreshMonitor, 1200);
}
function renderMonitor() {
  if (!monData) return;
  const d = monData;
  document.getElementById('monTop').textContent = monSummary(d, monRes);
  document.getElementById('tuiAuthBanner').hidden = tuiAuth;
  document.getElementById('monUpd').hidden = !tuiAuth;
  const list = document.getElementById('monList'); list.innerHTML = '';
  if (!tuiServices.length) list.append(monEl('div', 'msub', '등록된 서비스 없음'));
  tuiServices.forEach((sv, idx) => {
    const dotCls = sv.alive ? (sv.portOk ? 'on' : 'half') : (sv.expectedOff ? '' : 'bad');
    const sub = (sv.alive ? '켜짐' : (sv.expectedOff ? '꺼짐(의도적)' : '꺼짐')) +
      (sv.port ? ' · 포트 ' + sv.port : '') + (sv.taskState ? ' · ' + sv.taskState : '');
    const row = monRow(dotCls, sv.name, idx === tuiSel ? '' : sub, {
      sel: idx === tuiSel,
      onclick: () => { tuiSel = idx; renderMonitor(); },
    });
    list.append(row);
    if (idx === tuiSel) list.append(monDetail(sv));
  });
  const ssh = d.ssh || { state: 'none', devices: [] };
  const sshEl = document.getElementById('monSsh'); sshEl.innerHTML = '';
  const age = ssh.ageSeconds == null ? '' : (ssh.ageSeconds < 90 ? ssh.ageSeconds + '초 전' : Math.round(ssh.ageSeconds / 60) + '분 전');
  if (ssh.state !== 'fresh') {
    sshEl.append(monRow(ssh.state === 'stale' ? 'half' : '',
      ssh.state === 'stale' ? 'Muse VM 갱신 끊김' : 'Muse VM 갱신 기록 없음',
      age ? '마지막 갱신 ' + age : ''));
  }
  for (const dev of ssh.devices) {
    sshEl.append(monRow(ssh.state !== 'fresh' ? '' : (dev.ok ? 'on' : 'bad'), dev.name,
      (dev.ok ? 'SSH 연결됨' : 'SSH 실패') + (dev.ms ? ' · ' + dev.ms + 'ms' : '') +
      (!dev.ok && dev.error ? ' · ' + dev.error : '') + (age ? ' · 확인 ' + age : '')));
  }
  if (!ssh.devices.length && ssh.state === 'fresh') sshEl.textContent = '없음';
  const ov = d.overview || { tasks: [], processes: [] };
  const tkEl = document.getElementById('monTasks'); tkEl.innerHTML = '';
  for (const tk of ov.tasks) {
    tkEl.append(monRow(tk.state === 'Running' ? 'on' : '', tk.name,
      tk.state + (tk.last ? ' · 마지막 ' + tk.last : '')));
  }
  if (!ov.tasks.length) tkEl.textContent = '없음';
  const prEl = document.getElementById('monProcs'); prEl.innerHTML = '';
  for (const pr of ov.processes) prEl.append(monRow('on', pr.name, 'PID ' + pr.pid + ' · ' + pr.mem + 'MB'));
  if (!ov.processes.length) prEl.textContent = '없음';
}
async function refreshMonitor() {
  if (view !== 'main') return;
  try {
    const [r, resR] = await Promise.all([
      fetch('/api/status'),
      fetch('/api/resources').catch(() => null),
    ]);
    if (!r.ok) throw new Error(r.status);
    const d = await r.json();
    tuiServices = d.services || []; tuiAuth = !!d.authenticated; monData = d;
    if (resR && resR.ok) { try { monRes = await resR.json(); } catch (e) { monRes = null; } }
    if (tuiSel >= tuiServices.length) tuiSel = Math.max(0, tuiServices.length - 1);
    renderMonitor();
    monLoaded = true;
    if (view === 'main') hideLoading();
    refreshStorageSummary();
    if (repoOpen) refreshRepo(false);
  } catch (e) {
    if (!monLoaded) return;  // 첫 로딩 중에는 중앙 로딩 배너를 유지한다
    document.getElementById('monList').textContent = '연결 실패, 다시 시도 중…';
  }
}
setInterval(() => { if (!document.hidden) refreshMonitor(); }, 5000);
