// M11 탭: Mdir III 스타일 읽기 전용 듀얼 패널. 색·형식 정본은 tools/m11-opentui의 theme.ts·config.ts·fs.ts.
var m11 = {
  active: 0,
  sort: (SS.m11 && SS.m11.sortDefault) || 'name',
  reverse: false,
  hidden: false,
  search: '',
  searchAt: 0,
  rootPath: '',
  rootIndex: 0,
  rootGen: 0,
  roots: [],
  preview: null,
  op: null,
  agents: null,
  agentOp: null,
  agentOut: null,
  agentOpen: false,
  panels: [
    { path: '', data: null, cursor: 0, selected: new Set(), error: '', loading: false, seq: 0 },
    { path: '', data: null, cursor: 0, selected: new Set(), error: '', loading: false, seq: 0 },
  ],
};
const M11SORT = { name: 'Name', ext: 'Ext', size: 'Size', date: 'Date', none: 'None' };
// 활성 테마(core.THEMES 정본)의 팔레트를 M11 크롬·패널 CSS 변수에 적용한다.
// 파일명 확장자색(m11Color)은 오리지널 Mdir III 색이라 건드리지 않는다.
function applyThemePalette(pal) {
  const el = document.getElementById('m11');
  if (!el || !pal) return;
  const rgb = role => (Array.isArray(pal[role]) && pal[role].length >= 3)
    ? 'rgb(' + pal[role].slice(0, 3).join(',') + ')' : '';
  const map = {
    '--m11-bg': 'bg', '--m11-top-bg': 'top_bg', '--m11-top-fg': 'text_bright',
    '--m11-border': 'border', '--m11-border-bright': 'border_bright',
    '--m11-accent': 'accent', '--m11-text-dim': 'text_dim', '--m11-text-bright': 'text_bright',
    '--m11-status-bg': 'sel_bg', '--m11-status-fg': 'sel_fg',
    '--m11-menu-bg': 'label_bg', '--m11-menu-fg': 'label_fg', '--m11-key': 'accent',
    '--m11-sel-bg': 'sel_bg', '--m11-sel-fg': 'sel_fg', '--m11-down': 'down',
  };
  for (const name in map) {
    const value = rgb(map[name]);
    if (value) el.style.setProperty(name, value);
  }
}
function m11DispWidth(s) {
  let w = 0;
  for (const c of s) {
    if (/\p{Mark}/u.test(c)) continue;
    const cp = c.codePointAt(0);
    const wide = (cp >= 0x1100 && (cp <= 0x115f || cp === 0x2329 || cp === 0x232a ||
      (cp >= 0x2e80 && cp <= 0xa4cf && cp !== 0x303f) || (cp >= 0xac00 && cp <= 0xd7a3) ||
      (cp >= 0xf900 && cp <= 0xfaff) || (cp >= 0xfe30 && cp <= 0xfe4f) ||
      (cp >= 0xff00 && cp <= 0xff60) || (cp >= 0xffe0 && cp <= 0xffe6) ||
      (cp >= 0x1f300 && cp <= 0x1f64f) || (cp >= 0x1f900 && cp <= 0x1f9ff) ||
      (cp >= 0x20000 && cp <= 0x3fffd)));
    w += wide ? 2 : 1;
  }
  return w;
}
function m11PadEnd(s, n) { const p = n - m11DispWidth(s); return p > 0 ? s + ' '.repeat(p) : s; }
function m11PadStart(s, n) { const p = n - m11DispWidth(s); return p > 0 ? ' '.repeat(p) + s : s; }
function m11Trunc(s, n) {
  if (n <= 0) return '';
  if (m11DispWidth(s) <= n) return s;
  const limit = n - 1;
  let out = '', w = 0;
  for (const c of s) {
    const cw = /\p{Mark}/u.test(c) ? 0 : m11DispWidth(c);
    if (w + cw > limit) break;
    out += c; w += cw;
  }
  return out + '…';
}
function m11Esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
function m11Color(entry) {
  const c = SS.m11 || {};
  if (entry.is_dir || entry.is_up) return c.dirColor || '#AA5500';
  return (c.extColors || {})[String(entry.ext || '').toLowerCase()] || c.defaultFileColor || '#AAAAAA';
}
function m11Qs(path) {
  const q = new URLSearchParams({ path, sort: m11.sort, reverse: m11.reverse ? '1' : '0', hidden: m11.hidden ? '1' : '0' });
  if (m11.rootPath) q.set('root', m11.rootPath);
  if (token) q.set('t', token);
  return q;
}
async function m11Load(index, path, focusName) {
  if (!m11) return;
  const p = m11.panels[index];
  const gen = m11.rootGen;
  const seq = (p.seq || 0) + 1;
  p.seq = seq;
  p.loading = true;
  try {
    const r = await fetch('/api/m11/list?' + m11Qs(path || ''));
    const d = await r.json();
    // 더 새 요청이 떴거나 루트 선택이 바뀌었으면 이전 응답은 버린다(낡은 루트로 되돌리지 않음)
    if (seq !== p.seq || gen !== m11.rootGen) return;
    if (!r.ok) throw new Error(d.error || r.status);
    p.data = d; p.path = d.path || ''; p.error = '';
    if (Array.isArray(d.roots)) m11.roots = d.roots;
    if (typeof d.root_index === 'number') m11.rootIndex = d.root_index;
    if (d.root) m11.rootPath = d.root;
    p.cursor = 0;
    if (focusName) {
      const found = (d.entries || []).findIndex(e => e.name === focusName);
      if (found >= 0) p.cursor = found;
    }
    p.selected.clear();
    document.getElementById('m11Msg').textContent = '';
  } catch (e) {
    if (seq !== p.seq || gen !== m11.rootGen) return;
    p.error = e.message;
    document.getElementById('m11Msg').textContent = '읽기 실패: ' + e.message;
  }
  p.loading = false;
  m11Render();
}
function refreshM11() {
  if (!m11) return;
  if (!m11.panels[0].data) { m11Load(0, ''); m11Load(1, ''); }
  else m11Render();
}
function m11SwitchPanel() { m11.active = (m11.active + 1) % 2; m11Render(); }
function m11Probe(fn) {
  const el = document.createElement('div');
  el.style.cssText = 'position:absolute;visibility:hidden;white-space:pre;font-family:ui-monospace,Menlo,Consolas,monospace;font-size:var(--base-font);';
  document.body.appendChild(el);
  const res = fn(el);
  el.remove();
  return res;
}
function m11PanelCols(el) {
  const cw = m11Probe(probe => {
    probe.style.lineHeight = '1';
    probe.textContent = 'M'.repeat(20);
    return probe.getBoundingClientRect().width / 20;
  }) || 7.2;
  return Math.max(12, Math.floor((el.clientWidth || 640) / cw) - 2);
}
function m11LineHeight() {
  return m11Probe(probe => {
    probe.className = 'm11row';
    probe.style.height = '';
    probe.textContent = 'M';
    return probe.getBoundingClientRect().height || 16;
  });
}
function m11RowHtml(entry, width, isCursor, selected) {
  const mark = selected ? '*' : ' ';
  const nameW = Math.max(6, Math.min(30, width - 32));
  const base = entry.is_up ? '..' : entry.name;
  const ext = entry.is_up ? '' : String(entry.ext || '');
  const namePart = m11PadEnd(mark, 1) + m11PadEnd(m11Trunc(base, nameW), nameW) + ' ' + m11PadEnd(m11Trunc(ext, 4), 4);
  const metaPart = ' ' + m11PadStart(String(entry.size_text || ''), 10) + ' ' + m11PadEnd(String(entry.time || ''), 14);
  const used = m11DispWidth(namePart) + m11DispWidth(metaPart);
  const rest = used < width ? ' '.repeat(width - used) : '';
  const text = m11PadEnd(m11Trunc(namePart + metaPart, width), width);
  if (isCursor) return '<span style="background:var(--m11-sel-bg);color:var(--m11-sel-fg);font-weight:bold">' + m11Esc(text) + '</span>';
  const bold = selected ? 'font-weight:bold;' : '';
  const color = m11Color(entry);
  const metaColor = selected ? 'var(--m11-text-bright)' : 'var(--m11-text-dim)';
  return '<span style="color:' + color + ';' + bold + '">' + m11Esc(namePart) + '</span>' +
    '<span style="color:' + metaColor + ';' + bold + '">' + m11Esc(metaPart + rest) + '</span>';
}
function m11RenderPanel(index, visible) {
  const p = m11.panels[index];
  const host = document.getElementById('m11Panel' + index);
  const active = index === m11.active;
  const border = active ? 'var(--m11-border-bright)' : 'var(--m11-border)';
  const innerW = m11PanelCols(host);
  const d = p.data;
  const title = (index === 0 ? ' Left ' : ' Right ') + ' ' + (d ? d.abs : '') + ' ';
  const titleT = m11Trunc(title, Math.max(4, innerW - 2));
  const topMid = m11PadEnd('═ ' + titleT + ' ' + '═'.repeat(Math.max(0, innerW - m11DispWidth(titleT) - 3)), innerW);
  let out = '<div class="m11row" style="color:' + border + '">╔' + m11Esc(topMid) + '╗</div>';
  const nameW = Math.max(6, Math.min(30, innerW - 32));
  const headRaw = m11PadEnd(' ', 1) + m11PadEnd('Name', nameW) + ' ' + m11PadEnd('Ext', 4) + ' ' + m11PadStart('Size', 10) + ' ' + m11PadEnd('Modified', 14);
  out += '<div class="m11row"><span style="color:' + border + '">║</span><span style="color:var(--m11-accent)">' + m11Esc(m11PadEnd(m11Trunc(headRaw, innerW), innerW)) + '</span><span style="color:' + border + '">║</span></div>';
  out += '<div class="m11row" style="color:' + border + '">╠' + '═'.repeat(innerW) + '╣</div>';
  if (!d) {
    out += '<div class="m11row"><span style="color:' + border + '">║</span><span style="color:var(--m11-text-dim)">' + m11Esc(m11PadEnd('  불러오는 중…', innerW)) + '</span><span style="color:' + border + '">║</span></div>';
  } else if (p.error) {
    out += '<div class="m11row"><span style="color:' + border + '">║</span><span style="color:var(--m11-down)">' + m11Esc(m11PadEnd(m11Trunc('  오류: ' + p.error, innerW), innerW)) + '</span><span style="color:' + border + '">║</span></div>';
  } else {
    const entries = d.entries || [];
    let scrollTop = p.cursor >= visible ? p.cursor - visible + 1 : 0;
    if (p.cursor < scrollTop) scrollTop = p.cursor;
    for (let r = 0; r < visible; r++) {
      const idx = scrollTop + r;
      const entry = entries[idx];
      const rowHtml = entry
        ? m11RowHtml(entry, innerW, idx === p.cursor, p.selected.has(entry.rel))
        : m11Esc(m11PadEnd('', innerW));
      out += '<div class="m11row" data-row="' + idx + '"><span style="color:' + border + '">║</span><span>' + rowHtml + '</span><span style="color:' + border + '">║</span></div>';
    }
  }
  out += '<div class="m11row" style="color:' + border + '">╚' + '═'.repeat(innerW) + '╝</div>';
  host.innerHTML = out;
}
function m11Render() {
  if (!m11) return;
  const d0 = m11.panels[m11.active].data || m11.panels[0].data;
  if (!d0) { m11RenderPanel(0, 6); m11RenderPanel(1, 6); return; }
  document.getElementById('m11TopLeft').textContent = 'M11  ' + d0.display_path;
  document.getElementById('m11TopRight').textContent = d0.volume;
  const screenH = document.getElementById('m11Screen').clientHeight || 300;
  const visible = Math.max(3, Math.floor(screenH / m11LineHeight()) - 6);
  m11RenderPanel(0, visible);
  m11RenderPanel(1, visible);
  const counts = d0.counts || {};
  const activePanel = m11.panels[m11.active];
  const sortLabel = (M11SORT[d0.sort] || d0.sort) + (m11.reverse ? ' ↓' : ' ↑');
  let status = ' ' + counts.files + ' File   ' + counts.dirs + ' Dir   ' + (counts.bytes_text || '0') + ' Byte   ' +
    (counts.free_text || '0') + ' Free   Sel:' + activePanel.selected.size + '   Sort:' + sortLabel +
    '   Root:' + (d0.root_label || '');
  if (m11.hidden) status += '   Hidden';
  if (m11.search) status += '   Find:' + m11.search;
  if (activePanel.error) status = ' 오류: ' + activePanel.error;
  document.getElementById('m11Status').textContent = status;
  document.getElementById('m11Root').textContent = '루트: ' + (d0.root_label || '');
  document.querySelectorAll('#m11Bar [data-m11-sort]').forEach(b => b.classList.toggle('on', b.dataset.m11Sort === m11.sort));
  document.getElementById('m11Rev').textContent = m11.reverse ? '내림 ↓' : '오름 ↑';
  document.getElementById('m11Rev').classList.toggle('on', m11.reverse);
  document.getElementById('m11Hidden').textContent = m11.hidden ? '숨김: 표시' : '숨김: 숨김';
  document.getElementById('m11Hidden').classList.toggle('on', m11.hidden);
  document.getElementById('m11Menu').innerHTML =
    '<span class="k">Tab</span>=Panel  <span class="k">↑↓/j k</span>=Move  <span class="k">PgUp/PgDn</span>=Page  ' +
    '<span class="k">Enter</span>=Open  <span class="k">BS</span>=Parent  <span class="k">Space</span>=Select  ' +
    '<span class="k">*</span>=Invert  <span class="k">a/Alt-U</span>=All  <span class="k">o</span>=Sort dir  ' +
    '<span class="k">/</span>=Find  <span class="k">^L/n</span>=Next  <span class="k">v/F3</span>=Preview  ' +
    '<span class="k">[ ]</span>=Root  <span class="k">H</span>=Hidden  <span class="k">c/F5</span>=Copy  ' +
    '<span class="k">m/F6</span>=Move  <span class="k">R/F2</span>=Rename  <span class="k">K/F7</span>=Mkdir  ' +
    '<span class="k">d/F8</span>=Delete  <span class="k">e/F9</span>=Agent' +
    (m11.agentOut ? '  <span class="k">g</span>=결과' : '') +
    '  <span class="k">Esc</span>=Clear';
}
function m11ClearSearch() {
  m11.search = '';
  m11.searchAt = 0;
  const inp = document.getElementById('m11Search');
  if (inp) inp.value = '';
}
function m11Open(idx) {
  const p = m11.panels[m11.active];
  const entries = (p.data && p.data.entries) || [];
  const entry = entries[idx];
  if (!entry) return;
  if (entry.is_up) { m11Parent(); return; }
  if (entry.is_dir) { m11ClearSearch(); m11Load(m11.active, entry.rel); return; }
  document.getElementById('m11Msg').textContent = '읽기 전용: 파일 실행은 터미널 m11에서 합니다.';
  m11Render();
}
function m11Parent() {
  const p = m11.panels[m11.active];
  if (!p.data || p.data.parent === null || p.data.parent === undefined) {
    document.getElementById('m11Msg').textContent = '저장소 루트보다 위로는 갈 수 없습니다.';
    return;
  }
  const cur = p.path ? p.path.split('/').pop() : '';
  m11ClearSearch();
  m11Load(m11.active, p.data.parent, cur);
}
function m11ToggleSelect() {
  const p = m11.panels[m11.active];
  const entries = (p.data && p.data.entries) || [];
  const entry = entries[p.cursor];
  if (!entry || entry.is_up) return;
  if (p.selected.has(entry.rel)) p.selected.delete(entry.rel); else p.selected.add(entry.rel);
  if (p.cursor < entries.length - 1) p.cursor++;
  m11Render();
}
function m11SelectAll() {
  const p = m11.panels[m11.active];
  const entries = (p.data && p.data.entries) || [];
  const all = entries.filter(e => !e.is_up);
  if (all.length && all.every(e => p.selected.has(e.rel))) p.selected.clear();
  else { p.selected.clear(); for (const e of all) p.selected.add(e.rel); }
  m11Render();
}
function m11InvertSelect() {
  const p = m11.panels[m11.active];
  const entries = (p.data && p.data.entries) || [];
  const next = new Set();
  for (const e of entries) if (!e.is_up && !p.selected.has(e.rel)) next.add(e.rel);
  p.selected.clear();
  for (const r of next) p.selected.add(r);
  m11Render();
}
function m11ReloadBoth() {
  return Promise.all([m11Load(0, m11.panels[0].path), m11Load(1, m11.panels[1].path)]);
}
function m11QuickIndices(entries, query) {
  const needle = String(query || '').trim().toLowerCase();
  if (!needle) return [];
  const out = [];
  for (let i = 0; i < entries.length; i++) {
    const e = entries[i];
    if (!e || e.is_up) continue;
    if (String(e.name || '').toLowerCase().includes(needle)) out.push(i);
  }
  return out;
}
function m11QuickJump(entries, query, start) {
  const hits = m11QuickIndices(entries, query);
  if (!hits.length || !entries.length) return -1;
  const hitSet = new Set(hits);
  const s = (((Number(start) || 0) % entries.length) + entries.length) % entries.length;
  for (let off = 0; off < entries.length; off++) {
    const idx = (s + off) % entries.length;
    if (hitSet.has(idx)) return idx;
  }
  return -1;
}
function m11SearchApply(fromTop) {
  const p = m11.panels[m11.active];
  const entries = (p.data && p.data.entries) || [];
  const idx = m11QuickJump(entries, m11.search, fromTop ? 0 : p.cursor + 1);
  if (idx >= 0) {
    p.cursor = idx;
    document.getElementById('m11Msg').textContent = '';
  } else if (m11.search) {
    document.getElementById('m11Msg').textContent = '찾는 항목 없음: ' + m11.search;
  }
  m11Render();
  return idx;
}
function m11NextMatch() {
  if (!m11.search) return false;
  m11SearchApply(false);
  return true;
}
function m11CycleRoot(step) {
  if (!m11.roots.length) return;
  const n = m11.roots.length;
  m11.rootIndex = ((m11.rootIndex + (step >= 0 ? 1 : -1)) % n + n) % n;
  m11.rootPath = m11.roots[m11.rootIndex].path;
  m11.rootGen = (m11.rootGen || 0) + 1;
  m11.search = '';
  m11.searchAt = 0;
  const searchInput = document.getElementById('m11Search');
  if (searchInput) searchInput.value = '';
  for (const p of m11.panels) { p.path = ''; p.cursor = 0; p.selected.clear(); p.error = ''; p.data = null; }
  if (m11.op) m11CloseOp();
  m11CloseAgentOp();
  m11CloseAgentOut();
  m11.agentOut = null;
  m11ClosePreview();
  m11Load(0, '');
  m11Load(1, '');
}
function m11ClosePreview() {
  m11.preview = null;
  const el = document.getElementById('m11Preview');
  if (el) el.style.display = 'none';
}
function m11OpTargets() {
  const p = m11.panels[m11.active];
  const entries = (p.data && p.data.entries) || [];
  const valid = new Set(entries.filter(e => !e.is_up).map(e => String(e.rel || '')));
  valid.delete('');
  const picked = Array.from(p.selected).filter(r => valid.has(r));
  if (picked.length) return picked;
  const cur = entries[p.cursor];
  if (cur && !cur.is_up && valid.has(String(cur.rel || ''))) return [String(cur.rel)];
  return [];
}
function m11DirInput() {
  const p = m11.panels[m11.active];
  const base = String(p.path || '').replace(/^\/+|\/+$/g, '');
  return base ? base + '/' : './';
}
function m11OpenOp(kind, targets, input) {
  const p = m11.panels[m11.active];
  const entries = (p.data && p.data.entries) || [];
  const dirSet = new Set(entries.filter(e => e.is_dir && !e.is_up).map(e => String(e.rel || '')));
  const recursive = (targets || []).some(r => dirSet.has(r));
  m11.op = { kind, targets: targets || [], input: input || '', recursive, root: m11.rootPath || '' };
  const el = document.getElementById('m11Op');
  const title = document.getElementById('m11OpTitle');
  const text = document.getElementById('m11OpText');
  const inp = document.getElementById('m11OpInput');
  const hint = document.getElementById('m11OpHint');
  const ok = document.getElementById('m11OpOk');
  if (kind === 'delete') {
    title.textContent = '삭제 확인';
    hint.textContent = 'Enter/y 확인 · Esc 취소';
    text.textContent = '정말 삭제할까요? ' + m11.op.targets.join(', ') +
      (recursive ? ' (폴더는 내용까지 삭제)' : '');
    inp.style.display = 'none';
    ok.textContent = '삭제';
  } else {
    const label = { copy: '복사', move: '이동', mkdir: '폴더 만들기', rename: '이름 변경' }[kind] || kind;
    title.textContent = label + (m11.op.targets.length ? ': ' + m11.op.targets.join(', ') : '');
    hint.textContent = 'Enter 확인 · Esc 취소';
    text.textContent = kind === 'mkdir' ? '새 폴더 경로:' : kind === 'rename' ? '새 이름:' : '대상 경로:';
    inp.style.display = '';
    inp.value = m11.op.input || '';
    ok.textContent = '확인';
  }
  el.style.display = 'flex';
  document.getElementById('m11Msg').textContent = '';
  if (kind === 'delete') ok.focus();
  else { inp.focus(); inp.select(); }
}
function m11CloseOp() {
  m11.op = null;
  const el = document.getElementById('m11Op');
  if (el) el.style.display = 'none';
  const inp = document.getElementById('m11OpInput');
  if (inp) inp.blur();
}
function m11OpStart(kind) {
  const targets = kind === 'mkdir' ? [] : m11OpTargets();
  if (kind !== 'mkdir' && !targets.length) {
    document.getElementById('m11Msg').textContent = '작업할 항목이 없습니다.';
    m11Render();
    return;
  }
  if (kind === 'rename') {
    const p = m11.panels[m11.active];
    const entries = (p.data && p.data.entries) || [];
    const entry = entries[p.cursor];
    if (!entry || entry.is_up) return;
    m11OpenOp('rename', [String(entry.rel || entry.name)], String(entry.name || ''));
    return;
  }
  m11OpenOp(kind, targets, m11DirInput());
}
async function m11SubmitOp() {
  const op = m11.op;
  if (!op) return;
  const inp = document.getElementById('m11OpInput');
  const value = inp ? inp.value : '';
  m11CloseOp();
  const payload = { root: op.root || '' };
  let path = '/api/m11/';
  if (op.kind === 'copy' || op.kind === 'move') {
    payload.src = op.targets; payload.dest = value; path += op.kind;
  } else if (op.kind === 'mkdir') {
    payload.dest = value; path += 'mkdir';
  } else if (op.kind === 'rename') {
    const name = String(value || '').trim();
    if (!name || name === '.' || name === '..' || name.includes('/') || name.includes('\\')) {
      document.getElementById('m11Msg').textContent = '이름이 올바르지 않습니다.';
      return;
    }
    payload.src = op.targets[0] || ''; payload.name = name; path += 'rename';
  } else if (op.kind === 'delete') {
    payload.src = op.targets; payload.confirm = true; payload.recursive = !!op.recursive;
    path += 'delete';
  }
  const q = new URLSearchParams();
  if (token) q.set('t', token);
  let message = '';
  try {
    const r = await fetch(path + (q.toString() ? '?' + q.toString() : ''), {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || r.status);
    const label = { copy: '복사', move: '이동', mkdir: '폴더 생성', rename: '이름 변경', delete: '삭제' }[op.kind] || op.kind;
    message = label + ' 완료';
  } catch (err) {
    message = '작업 실패: ' + err.message;
  }
  await m11ReloadBoth();
  document.getElementById('m11Msg').textContent = message;
}
async function m11OpenPreview() {
  const p = m11.panels[m11.active];
  const entries = (p.data && p.data.entries) || [];
  const entry = entries[p.cursor];
  if (!entry || entry.is_up) return;
  if (entry.is_dir) {
    document.getElementById('m11Msg').textContent = '미리보기는 파일에서만 엽니다.';
    m11Render();
    return;
  }
  const q = new URLSearchParams({ path: String(entry.rel || entry.name || '') });
  if (m11.rootPath) q.set('root', m11.rootPath);
  if (token) q.set('t', token);
  try {
    const r = await fetch('/api/m11/preview?' + q.toString());
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || r.status);
    m11.preview = d;
  } catch (err) {
    m11.preview = { name: entry.name, error: err.message, lines: [] };
  }
  const el = document.getElementById('m11Preview');
  const body = document.getElementById('m11PvBody');
  const title = document.getElementById('m11PvTitle');
  if (!m11.preview.error) {
    title.textContent = 'Preview: ' + m11.preview.name + '  ' + (m11.preview.size_text || '') +
      '  Lines:' + (m11.preview.line_count || 0) + (m11.preview.truncated ? '  Truncated' : '');
    body.innerHTML = (m11.preview.lines || []).map((ln, i) =>
      '<span class="pvln">' + String(i + 1).padStart(4, ' ') + ' │ </span>' + m11Esc(ln)).join('\n');
  } else {
    title.textContent = 'Preview 오류: ' + m11.preview.name;
    body.textContent = String(m11.preview.error);
  }
  body.scrollTop = 0;
  el.style.display = 'flex';
  document.getElementById('m11Msg').textContent = '';
}
function m11PreviewScroll(lines) {
  const body = document.getElementById('m11PvBody');
  if (!body) return;
  const lh = m11LineHeight() || 16;
  body.scrollTop = Math.max(0, body.scrollTop + lines * lh);
}
function m11AgentLimits() {
  const a = (SS.m11 && SS.m11.agent) || {};
  return { maxPaths: a.maxPaths || 20, maxPrompt: a.maxPrompt || 2000, timeoutSeconds: a.timeoutSeconds || 120 };
}
async function m11LoadAgents() {
  const q = new URLSearchParams();
  if (m11.rootPath) q.set('root', m11.rootPath);
  if (token) q.set('t', token);
  const r = await fetch('/api/m11/agents' + (q.toString() ? '?' + q.toString() : ''));
  const d = await r.json();
  if (!r.ok) throw new Error(d.error || r.status);
  m11.agents = d;
  return d;
}
function m11AgentOpMsg(text) {
  const el = document.getElementById('m11AgMsg');
  if (el) el.textContent = text || '';
}
async function m11OpenAgentOp() {
  const targets = m11OpTargets();
  if (!targets.length) {
    document.getElementById('m11Msg').textContent = '보낼 항목이 없습니다.';
    m11Render();
    return;
  }
  m11ClosePreview();
  m11CloseOp();
  m11.agentOp = { targets, root: m11.rootPath || '' };
  const op = m11.agentOp;
  const el = document.getElementById('m11AgentOp');
  const sel = document.getElementById('m11AgSel');
  const inp = document.getElementById('m11AgPrompt');
  const send = document.getElementById('m11AgSend');
  document.getElementById('m11AgTargets').textContent = '첨부: ' + targets.join(', ');
  if (sel) sel.innerHTML = '';
  if (inp) inp.value = '';
  if (send) send.disabled = true;
  m11AgentOpMsg('에이전트 목록 불러오는 중…');
  el.style.display = 'flex';
  document.getElementById('m11Msg').textContent = '';
  if (inp) inp.focus();
  try {
    const d = await m11LoadAgents();
    if (m11.agentOp !== op) return;
    const agents = d.agents || [];
    if (sel) {
      sel.innerHTML = '';
      for (const a of agents) {
        const opt = document.createElement('option');
        opt.value = a.alias;
        opt.textContent = a.label || a.alias;
        sel.appendChild(opt);
      }
      if (d.default) sel.value = d.default;
    }
    if (!d.bridge) {
      m11AgentOpMsg('에이전트 브리지를 사용할 수 없습니다.');
      if (send) send.disabled = true;
      return;
    }
    if (!agents.length) {
      m11AgentOpMsg('활성 에이전트가 없습니다.');
      if (send) send.disabled = true;
      return;
    }
    m11AgentOpMsg('');
    if (send) send.disabled = false;
    if (inp) inp.focus();
  } catch (err) {
    if (m11.agentOp !== op) return;
    m11AgentOpMsg('에이전트 목록 실패: ' + err.message);
    if (send) send.disabled = true;
  }
}
function m11CloseAgentOp() {
  m11.agentOp = null;
  const el = document.getElementById('m11AgentOp');
  if (el) el.style.display = 'none';
  const inp = document.getElementById('m11AgPrompt');
  if (inp) inp.blur();
}
async function m11SubmitAgent() {
  const op = m11.agentOp;
  if (!op || op.running) return;
  const limits = m11AgentLimits();
  const sel = document.getElementById('m11AgSel');
  const inp = document.getElementById('m11AgPrompt');
  const send = document.getElementById('m11AgSend');
  const agent = sel ? String(sel.value || '') : '';
  const prompt = inp ? String(inp.value || '').trim() : '';
  if (!agent) { m11AgentOpMsg('에이전트를 선택하세요.'); return; }
  if (!prompt) { m11AgentOpMsg('프롬프트를 입력하세요.'); return; }
  if ([...prompt].length > limits.maxPrompt) {
    m11AgentOpMsg('프롬프트가 너무 깁니다(최대 ' + limits.maxPrompt + '자).');
    return;
  }
  if (op.targets.length > limits.maxPaths) {
    m11AgentOpMsg('첨부 경로가 너무 많습니다(최대 ' + limits.maxPaths + '개).');
    return;
  }
  op.running = true;
  const gen = m11.rootGen;
  if (send) send.disabled = true;
  m11AgentOpMsg('에이전트 실행 중…');
  const q = new URLSearchParams();
  if (token) q.set('t', token);
  try {
    const r = await fetch('/api/m11/agent' + (q.toString() ? '?' + q.toString() : ''), {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ root: op.root || '', agent, prompt, paths: op.targets }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || r.status);
    // 루트가 바뀌었거나 다른 모달이 열렸으면 낡은 응답은 버린다
    if (gen !== m11.rootGen) return;
    if (m11.agentOp === op) m11CloseAgentOp();
    if (m11.agentOp) return;
    m11.agentOut = d;
    m11OpenAgentOut();
    document.getElementById('m11Msg').textContent = '에이전트 응답 완료: ' + d.agent;
  } catch (err) {
    if (gen !== m11.rootGen) return;
    op.running = false;
    if (m11.agentOp !== op) return;
    m11AgentOpMsg('에이전트 실패: ' + err.message);
    if (send) send.disabled = false;
  }
}
function m11OpenAgentOut() {
  const out = m11.agentOut;
  if (!out) return;
  m11ClosePreview();
  const title = document.getElementById('m11AgOutTitle');
  const body = document.getElementById('m11AgOutBody');
  const el = document.getElementById('m11Agent');
  if (out.error) {
    title.textContent = 'Agent 오류: ' + out.error;
    body.textContent = String(out.error || '');
  } else {
    title.textContent = 'Agent: ' + (out.agent || '') + '  Paths:' + ((out.paths || []).length) +
      '  ' + (out.elapsed_ms || 0) + 'ms' + (out.truncated ? '  Truncated' : '');
    const lines = String(out.reply || '').split('\n');
    body.innerHTML = lines.map((ln, i) =>
      '<span class="pvln">' + String(i + 1).padStart(4, ' ') + ' │ </span>' + m11Esc(ln)).join('\n');
  }
  body.scrollTop = 0;
  el.style.display = 'flex';
  m11.agentOpen = true;
  document.getElementById('m11Msg').textContent = '';
  m11Render();
}
function m11CloseAgentOut() {
  m11.agentOpen = false;
  const el = document.getElementById('m11Agent');
  if (el) el.style.display = 'none';
}
function m11AgentScroll(lines) {
  const body = document.getElementById('m11AgOutBody');
  if (!body) return;
  const lh = m11LineHeight() || 16;
  body.scrollTop = Math.max(0, body.scrollTop + lines * lh);
}
function m11Key(e) {
  const k = e.key;
  if (m11.agentOp) {
    if (k === 'Escape') { e.preventDefault(); m11CloseAgentOp(); return true; }
    const targetTag = (e.target && e.target.tagName ? e.target.tagName.toLowerCase() : '');
    if (targetTag === 'input' || targetTag === 'textarea' || targetTag === 'select' || targetTag === 'button') return true;
    if (k.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
      const inp = document.getElementById('m11AgPrompt');
      if (inp) { inp.focus(); inp.value += k; }
    }
    e.preventDefault();
    return true;
  }
  if (m11.agentOpen) {
    if (k === 'Escape' || k === 'q' || k === 'Q') { m11CloseAgentOut(); e.preventDefault(); return true; }
    if (k === 'ArrowDown' || k === 'j') { m11AgentScroll(1); e.preventDefault(); return true; }
    if (k === 'ArrowUp' || k === 'k') { m11AgentScroll(-1); e.preventDefault(); return true; }
    if (k === 'PageDown' || k === ' ') { m11AgentScroll(10); e.preventDefault(); return true; }
    if (k === 'PageUp') { m11AgentScroll(-10); e.preventDefault(); return true; }
    if (k === 'Home') { const b = document.getElementById('m11AgOutBody'); if (b) b.scrollTop = 0; e.preventDefault(); return true; }
    if (k === 'End') { const b = document.getElementById('m11AgOutBody'); if (b) b.scrollTop = b.scrollHeight; e.preventDefault(); return true; }
    e.preventDefault();
    return true;
  }
  if (m11.op) {
    if (m11.op.kind === 'delete') {
      if (k === 'y' || k === 'Y' || k === 'Enter') { e.preventDefault(); m11SubmitOp(); return true; }
      if (k === 'Escape') {
        m11CloseOp();
        document.getElementById('m11Msg').textContent = '삭제 취소';
      }
      e.preventDefault();
      return true;
    }
    if (k === 'Escape') { e.preventDefault(); m11CloseOp(); return true; }
    return true;
  }
  if (m11.preview) {
    if (k === 'Escape' || k === 'v' || k === 'V' || k === 'F3') { m11ClosePreview(); e.preventDefault(); return true; }
    if (k === 'ArrowDown' || k === 'j') { m11PreviewScroll(1); e.preventDefault(); return true; }
    if (k === 'ArrowUp' || k === 'k') { m11PreviewScroll(-1); e.preventDefault(); return true; }
    if (k === 'PageDown' || k === ' ') { m11PreviewScroll(10); e.preventDefault(); return true; }
    if (k === 'PageUp') { m11PreviewScroll(-10); e.preventDefault(); return true; }
    if (k === 'Home') { const b = document.getElementById('m11PvBody'); if (b) b.scrollTop = 0; e.preventDefault(); return true; }
    if (k === 'End') { const b = document.getElementById('m11PvBody'); if (b) b.scrollTop = b.scrollHeight; e.preventDefault(); return true; }
    e.preventDefault();
    return true;
  }
  const p = m11.panels[m11.active];
  const entries = (p.data && p.data.entries) || [];
  if (!e.ctrlKey && !e.metaKey && !e.altKey) {
    if (k === 'F5' || k === 'c' || k === 'C') { m11OpStart('copy'); e.preventDefault(); return true; }
    if (k === 'F6' || k === 'm' || k === 'M') { m11OpStart('move'); e.preventDefault(); return true; }
    if (k === 'F7' || k === 'K') { m11OpStart('mkdir'); e.preventDefault(); return true; }
    if (k === 'F2' || k === 'R') { m11OpStart('rename'); e.preventDefault(); return true; }
    if (k === 'F8' || k === 'd' || k === 'D') { m11OpStart('delete'); e.preventDefault(); return true; }
  }
  if ((e.ctrlKey || e.metaKey) && (k === 'l' || k === 'L')) { m11NextMatch(); e.preventDefault(); return true; }
  if (k === 'ArrowUp' || k === 'k') { p.cursor = Math.max(0, p.cursor - 1); m11Render(); e.preventDefault(); return true; }
  if (k === 'ArrowDown' || k === 'j') { p.cursor = Math.min(entries.length - 1, p.cursor + 1); m11Render(); e.preventDefault(); return true; }
  if (k === 'PageUp') { p.cursor = Math.max(0, p.cursor - 20); m11Render(); e.preventDefault(); return true; }
  if (k === 'PageDown') { p.cursor = Math.min(entries.length - 1, p.cursor + 20); m11Render(); e.preventDefault(); return true; }
  if (k === 'Home') { p.cursor = 0; m11Render(); e.preventDefault(); return true; }
  if (k === 'End') { p.cursor = Math.max(0, entries.length - 1); m11Render(); e.preventDefault(); return true; }
  if (k === 'Enter') { m11Open(p.cursor); e.preventDefault(); return true; }
  if (k === 'Backspace') { m11Parent(); e.preventDefault(); return true; }
  if (k === ' ') { m11ToggleSelect(); e.preventDefault(); return true; }
  if (k === '*') { m11InvertSelect(); e.preventDefault(); return true; }
  if (k === 'u' || k === 'U' || k === 'a' || k === 'A' || (e.altKey && e.code === 'KeyU')) { m11SelectAll(); e.preventDefault(); return true; }
  if (k === 'o' || k === 'O') { m11.reverse = !m11.reverse; m11ReloadBoth(); e.preventDefault(); return true; }
  if (k === '[') { m11CycleRoot(-1); e.preventDefault(); return true; }
  if (k === ']') { m11CycleRoot(1); e.preventDefault(); return true; }
  if (k === 'v' || k === 'V' || k === 'F3') { m11OpenPreview(); e.preventDefault(); return true; }
  if (k === 'e' || k === 'E' || k === 'F9') { m11OpenAgentOp(); e.preventDefault(); return true; }
  if (k === 'g' || k === 'G') {
    if (m11.agentOut) m11OpenAgentOut();
    else document.getElementById('m11Msg').textContent = '에이전트 결과가 없습니다.';
    e.preventDefault();
    return true;
  }
  if (k === 'n' || k === 'N') { m11NextMatch(); e.preventDefault(); return true; }
  if (k === 'h' || k === 'H') { m11.hidden = !m11.hidden; m11ReloadBoth(); e.preventDefault(); return true; }
  if (k === '/') {
    const inp = document.getElementById('m11Search');
    if (inp) { inp.focus(); inp.select(); }
    e.preventDefault();
    return true;
  }
  if (k === 'Escape') {
    if (m11.search) {
      m11.search = '';
      const inp = document.getElementById('m11Search');
      if (inp) inp.value = '';
      m11Render();
      e.preventDefault();
      return true;
    }
    if (p.selected.size) { p.selected.clear(); m11Render(); }
    e.preventDefault();
    return true;
  }
  if (k.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey && k !== ' ' && /[\x21-\x7e]/.test(k)) {
    const now = Date.now();
    if (now - (m11.searchAt || 0) > 1500) m11.search = '';
    m11.search += k;
    m11.searchAt = now;
    const inp = document.getElementById('m11Search');
    if (inp) inp.value = m11.search;
    m11SearchApply(true);
    e.preventDefault();
    return true;
  }
  return false;
}
document.querySelectorAll('#m11Bar [data-m11-sort]').forEach(btn => {
  btn.onclick = () => { m11.sort = btn.dataset.m11Sort; m11ReloadBoth(); };
});
document.getElementById('m11Rev').onclick = () => { m11.reverse = !m11.reverse; m11ReloadBoth(); };
document.getElementById('m11Hidden').onclick = () => { m11.hidden = !m11.hidden; m11ReloadBoth(); };
document.getElementById('m11Refresh').onclick = () => m11ReloadBoth();
document.getElementById('m11RootPrev').onclick = () => m11CycleRoot(-1);
document.getElementById('m11RootNext').onclick = () => m11CycleRoot(1);
const m11SearchInput = document.getElementById('m11Search');
if (m11SearchInput) {
  m11SearchInput.addEventListener('input', () => {
    m11.search = m11SearchInput.value;
    m11.searchAt = Date.now();
    m11SearchApply(true);
  });
  m11SearchInput.addEventListener('keydown', e => {
    e.stopPropagation();
    if (e.key === 'Enter') { e.preventDefault(); m11NextMatch(); m11SearchInput.blur(); }
    else if (e.key === 'Escape') {
      e.preventDefault();
      m11.search = '';
      m11SearchInput.value = '';
      m11SearchInput.blur();
      m11Render();
    }
  });
}
const m11OpInput = document.getElementById('m11OpInput');
if (m11OpInput) {
  m11OpInput.addEventListener('keydown', e => {
    e.stopPropagation();
    if (e.key === 'Enter') { e.preventDefault(); m11SubmitOp(); }
    else if (e.key === 'Escape') { e.preventDefault(); m11CloseOp(); }
  });
}
const m11OpOk = document.getElementById('m11OpOk');
if (m11OpOk) m11OpOk.onclick = () => m11SubmitOp();
const m11OpCancel = document.getElementById('m11OpCancel');
if (m11OpCancel) m11OpCancel.onclick = () => m11CloseOp();
const m11AgPrompt = document.getElementById('m11AgPrompt');
if (m11AgPrompt) {
  m11AgPrompt.addEventListener('keydown', e => {
    e.stopPropagation();
    if (e.isComposing || e.keyCode === 229) return;
    if (e.key === 'Enter') { e.preventDefault(); m11SubmitAgent(); }
    else if (e.key === 'Escape') { e.preventDefault(); m11CloseAgentOp(); }
  });
}
const m11AgSel = document.getElementById('m11AgSel');
if (m11AgSel) {
  m11AgSel.addEventListener('keydown', e => {
    e.stopPropagation();
    if (e.isComposing || e.keyCode === 229) return;
    if (e.key === 'Enter') { e.preventDefault(); m11SubmitAgent(); }
    else if (e.key === 'Escape') { e.preventDefault(); m11CloseAgentOp(); }
  });
}
const m11AgBody = document.getElementById('m11AgBody');
if (m11AgBody) {
  m11AgBody.addEventListener('mousedown', e => {
    const tag = e.target && e.target.tagName ? e.target.tagName.toLowerCase() : '';
    if (tag === 'input' || tag === 'textarea' || tag === 'select' || tag === 'button') return;
    e.preventDefault();
    const inp = document.getElementById('m11AgPrompt');
    if (inp) inp.focus();
  });
}
const m11AgentBtn = document.getElementById('m11AgentBtn');
if (m11AgentBtn) m11AgentBtn.onclick = () => m11OpenAgentOp();
const m11AgSend = document.getElementById('m11AgSend');
if (m11AgSend) m11AgSend.onclick = () => m11SubmitAgent();
const m11AgCancel = document.getElementById('m11AgCancel');
if (m11AgCancel) m11AgCancel.onclick = () => m11CloseAgentOp();
const m11AgOutClose = document.getElementById('m11AgOutClose');
if (m11AgOutClose) m11AgOutClose.onclick = () => m11CloseAgentOut();
document.getElementById('m11Panels').addEventListener('click', e => {
  const panelEl = e.target.closest('.m11panel');
  if (!panelEl) return;
  const idx = panelEl.id === 'm11Panel0' ? 0 : 1;
  m11.active = idx;
  const rowEl = e.target.closest('[data-row]');
  if (rowEl) {
    const row = Number(rowEl.dataset.row);
    if (!Number.isNaN(row)) { m11.panels[idx].cursor = row; m11Open(row); return; }
  }
  m11Render();
});
window.addEventListener('resize', () => { if (view === 'm11') m11Render(); });
if (view === 'm11') refreshM11();
