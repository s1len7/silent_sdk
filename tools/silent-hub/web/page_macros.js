// Macros 탭: 등록된 키보드 매크로 목록·검증 상태·안전한 dry-run 미리보기.
// 실제 키 입력(apply)은 tray-config.json macros.webApply가 true일 때만 버튼을 그리고
// 2단계 confirm + X-Silent-Tray-Action 헤더를 붙여 POST한다. 동적 값은 textContent로만 넣는다.
let macrosData = null;

function macToken() { return token ? '?t=' + encodeURIComponent(token) : ''; }
function macMsg(text) { document.getElementById('macMsg').textContent = text || ''; }

async function refreshMacros() {
  const list = document.getElementById('macList');
  if (!list) return;
  try {
    const r = await fetch('/api/macros' + macToken());
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || ('HTTP ' + r.status));
    macrosData = d;
    renderMacros();
  } catch (e) {
    list.textContent = '불러오기 실패: ' + e.message;
  }
}

function renderMacros() {
  const d = macrosData || {};
  const armed = d.webApply === true;
  const badge = document.getElementById('macBadge');
  badge.textContent = armed ? 'APPLY ARMED' : 'DRY-RUN ONLY';
  badge.className = armed ? 'm11badge armed' : 'm11badge';
  const status = document.getElementById('macStatus');
  const rows = d.macros || [];
  status.textContent = d.available
    ? ('검증 OK · ' + rows.length + '개' + (d.configFile ? ' · ' + d.configFile : ''))
    : ('검증 실패 · ' + (d.error || '') + (d.configFile ? ' · ' + d.configFile : ''));
  const list = document.getElementById('macList');
  list.textContent = '';
  if (!d.available) return;
  if (!rows.length) { list.textContent = '등록된 매크로 없음'; return; }
  rows.forEach(m => {
    const row = document.createElement('div');
    row.className = 'mrow';
    const name = document.createElement('span');
    name.className = 'mname';
    name.textContent = m.name + ' (' + m.steps + ' steps)' + (m.hasSecret ? ' [secret]' : '');
    row.appendChild(name);
    if (m.description) {
      const desc = document.createElement('span');
      desc.className = 'msub';
      desc.textContent = m.description;
      row.appendChild(desc);
    }
    const preview = document.createElement('button');
    preview.textContent = '미리보기';
    preview.onclick = () => macPreview(m.name);
    row.appendChild(preview);
    if (armed) {
      const run = document.createElement('button');
      run.textContent = '키 입력 실행';
      run.onclick = () => macApply(m.name);
      row.appendChild(run);
    }
    list.appendChild(row);
  });
}

async function macRun(name, apply, extraHeaders) {
  const headers = Object.assign({'Content-Type': 'application/json'}, extraHeaders || {});
  const r = await fetch('/api/macros/' + encodeURIComponent(name) + '/run' + macToken(), {
    method: 'POST', headers: headers, body: JSON.stringify({apply: !!apply}),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || ('HTTP ' + r.status));
  return d;
}

function macTraceText(d) {
  const trace = d.trace || [];
  const lines = ['[' + (d.dryRun ? 'DRY-RUN' : 'APPLIED') + '] ' + d.macro + ' (' + trace.length + ' steps)'];
  for (const row of trace) {
    if (row.type === 'delay') {
      lines.push('  delay: ' + row.delay_sec + 's (' + (row.applied ? 'waited' : 'skipped') + ')');
    } else if (row.type === 'text') {
      lines.push('  ' + row.index + ': text (len=' + row.length + ')');
    } else if (row.type === 'key') {
      lines.push('  ' + row.index + ': key ' + row.key);
    } else if (row.type === 'sleep') {
      lines.push('  ' + row.index + ': sleep ' + row.ms + 'ms');
    } else if (row.type === 'voice') {
      lines.push('  ' + row.index + ': voice backend=' + row.backend + ' elapsed=' + row.elapsed_ms);
    } else if (row.type === 'secret') {
      lines.push('  ' + row.index + ': secret ' + row.ref + ' -> ' + (row.value || '***'));
    } else {
      lines.push('  ' + row.index + ': ' + row.type);
    }
  }
  return lines.join('\n');
}

function macShowTrace(d) {
  const pre = document.getElementById('macTrace');
  pre.textContent = macTraceText(d);
  pre.hidden = false;
  document.getElementById('macTraceTitle').hidden = false;
}

async function macPreview(name) {
  macMsg('');
  try {
    const d = await macRun(name, false);
    macShowTrace(d);
    macMsg('미리보기 완료 (키 입력 없음)');
  } catch (e) {
    macMsg('미리보기 실패: ' + e.message);
  }
}

async function macApply(name) {
  if (!(macrosData && macrosData.webApply === true)) { macMsg('웹 실행이 꺼져 있습니다'); return; }
  if (!confirm('지금 포커스된 창에 키가 입력됩니다. 계속?')) return;
  if (!confirm('정말 실행할까요? 비밀값이 현재 창에 입력됩니다.')) return;
  macMsg('');
  try {
    const d = await macRun(name, true, {'X-Silent-Tray-Action': 'macros-apply'});
    macShowTrace(d);
    macMsg('실행 완료');
  } catch (e) {
    macMsg('실행 실패: ' + e.message);
  }
}

document.getElementById('macRefresh').onclick = () => { macMsg(''); refreshMacros(); };
