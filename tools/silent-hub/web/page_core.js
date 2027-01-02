const RAIN = __RAIN_GLYPHS_JSON__, SS = __SS_JSON__;
const params = new URLSearchParams(location.search);
// 전환 호환: 옛 Monitor URL(?view=main·monitor)은 Services로, 옛 Storage URL(?view=repo·repo_size)은 Storage로 연다.
// 별칭의 정본은 core.VIEW_ALIASES → SS.viewAliases다.
const VIEW_ALIASES = SS.viewAliases || {main: 'services', monitor: 'services', repo: 'storage', repo_size: 'storage'};
const _pvRaw = params.get('view');
const _pv = VIEW_ALIASES[_pvRaw] || _pvRaw;
const FRAME_VIEWS = SS.views.filter(v => v !== 'm11' && v !== 'settings' && v !== 'macros' && v !== 'storage');
let view = SS.views.includes(_pv) ? _pv : 'nexus';
const PAGE_VIEWS = Array.isArray(SS.pageViews) ? SS.pageViews : ['services', 'ssh', 'tasks', 'agents']; // 서버 tui_pages.PAGE_TITLES 정본
let pageSel = 0; // PAGE_VIEWS 공통 선택 하나 (콘솔 page_selected와 같은 규칙, 서버 렌더 sel과 같은 값)
let showLogs = false; // Services 페이지 로그 꼬리 5줄(L 토글, /api/frame?logs=1)
let scrcpyChecked = new Set(); // scrcpy 다중 선택 표시(시리얼) — 프레임에 chk로 넘겨 서버가 [x]/[ ]를 그린다
let tuiStatus = null, tuiAuth = false; // /api/status 스냅샷·인증 여부(페이지 항목 목록의 원천)
let pageMeta = null; // 마지막으로 그린 페이지 프레임의 {view,count,sel,item}(서버 스냅샷)
let state = ['IDLE', 'LISTENING', 'PROCESSING', 'SPEAKING'].includes(params.get('state')) ? params.get('state') : 'IDLE';
let rain = params.has('rain') ? params.get('rain') !== '0' : SS.rain !== false;
let drift = params.get('drift') === '1';
let queue = [], fetchFrame = 0, generation = 0, fetching = false;
let shown = 0, stalls = 0, statAt = performance.now();
let monLoaded = false;
const token = new URLSearchParams(location.search).get('t') || '';
const BASE_FONT = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--base-font')) || 12;
const scr = document.getElementById('scr'), msg = document.getElementById('msg'), fpsEl = document.getElementById('fps');
function buildLoadingBanner() {
  const b = document.getElementById('loadingBanner');
  if (b && SS.banner) b.textContent = SS.banner.join('\n');
}
function showLoading() {
  const el = document.getElementById('loading');
  if (!el) return;
  el.classList.remove('hide'); buildLoadingBanner();
}
function hideLoading() {
  const el = document.getElementById('loading');
  if (!el) return;
  el.classList.add('hide');
}

// 공용 busy UX 헬퍼(이슈 #209 Batch 0): 기존 버튼·상태 자리에 즉시 스피너를
// 얹는 얇은 래퍼다(새 UI를 만들지 않는다).
// - withBusy(el, label, fn, opts): el(버튼·입력·상태 요소 또는 배열)을 즉시
//   busy로 바꾸고 fn()을 실행한다. 버튼·입력은 disabled, 버튼이면 글자를
//   '⠋ label…'로 바꾼다(opts.keepButtonText로 유지 가능). 상태 요소(opts.status,
//   없으면 버튼이 아닌 el, 그것도 없으면 #msg)에는 같은 문구를 쓴다. 80ms마다
//   스피너 프레임만 다시 쓰고 3초를 넘기면 '(Ns)' 경과 초를 덧붙인다.
//   finally에서 원래 글자·disabled를 복원한다.
// - runBusy(key, label, fn, opts): 같은 key가 진행 중이면 중복 실행을 건너뛰고
//   console.debug + 상태 문구로 skip을 남긴다(이슈 #209 원칙 2).
const BUSY_FRAME_MS = 80, BUSY_SLOW_MS = 3000;
const busyActive = new Set();
function busyFrames() {
  return (SS.loadingFrames && SS.loadingFrames.length) ? SS.loadingFrames : '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏';
}
function busyText(label, frame, elapsedMs) {
  const frames = busyFrames();
  const spin = frames[frame % frames.length];
  let text = spin + ' ' + label + '…';
  if (elapsedMs >= BUSY_SLOW_MS) text += ' (' + Math.floor(elapsedMs / 1000) + 's)';
  return text;
}
function busyIsControl(el) {
  return !!el && ['BUTTON', 'INPUT', 'SELECT', 'TEXTAREA'].includes(el.tagName);
}
function busySkip(key, label, opts) {
  const text = (label || key) + ' 진행 중…';
  const target = (opts && opts.status) || msg;
  if (target) target.textContent = text;
  console.debug('[busy] skip', key, label || '');
}
async function withBusy(el, label, fn, opts = {}) {
  const all = (Array.isArray(el) ? el : [el]).filter(Boolean);
  const controls = all.filter(busyIsControl);
  const status = opts.status || (all.length === 1 && !busyIsControl(all[0]) ? all[0] : (controls.length ? null : msg));
  const saved = controls.map(node => ({node, disabled: node.disabled, text: node.tagName === 'BUTTON' ? node.textContent : null}));
  const statusSaved = status ? status.textContent : null;
  const started = performance.now();
  let frame = 0;
  const paint = () => {
    const text = busyText(label, frame++, performance.now() - started);
    for (const s of saved) {
      if (s.text !== null && !opts.keepButtonText) s.node.textContent = text;
      s.node.disabled = true;
    }
    if (status) status.textContent = text;
  };
  paint();
  const timer = setInterval(paint, BUSY_FRAME_MS);
  try {
    return await fn();
  } finally {
    clearInterval(timer);
    for (const s of saved) {
      s.node.disabled = s.disabled;
      if (s.text !== null) s.node.textContent = s.text;
    }
    if (status) status.textContent = statusSaved;
  }
}
async function runBusy(key, label, fn, opts = {}) {
  if (busyActive.has(key)) { busySkip(key, label, opts); return undefined; }
  busyActive.add(key);
  try {
    return await withBusy(opts.el || null, label, fn, opts);
  } finally {
    busyActive.delete(key);
  }
}

function esc(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
// tui.py가 쓰는 ANSI 부분집합(전경·배경 RGB, 굵게, 초기화)만 span으로 바꾼다
function ansiToHtml(s) {
  let out = '', fg = null, bg = null, bold = false, open = false;
  const parts = s.split(/(\x1b\[[0-9;]*m)/);
  for (const part of parts) {
    const m = part.match(/^\x1b\[([0-9;]*)m$/);
    if (m) {
      const codes = m[1] === '' ? [0] : m[1].split(';').map(Number);
      for (let i = 0; i < codes.length; i++) {
        if (codes[i] === 0) { fg = bg = null; bold = false; }
        else if (codes[i] === 1) bold = true;
        else if (codes[i] === 38 && codes[i + 1] === 2) { fg = codes.slice(i + 2, i + 5); i += 4; }
        else if (codes[i] === 48 && codes[i + 1] === 2) { bg = codes.slice(i + 2, i + 5); i += 4; }
      }
      continue;
    }
    if (!part) continue;
    if (open) { out += '</span>'; open = false; }
    const style = [];
    if (fg) style.push('color:rgb(' + fg.join(',') + ')');
    if (bg) style.push('background:rgb(' + bg.join(',') + ')');
    if (bold) style.push('font-weight:bold');
    if (style.length) { out += '<span style="' + style.join(';') + '">'; open = true; }
    out += esc(part);
  }
  if (open) out += '</span>';
  return out;
}
let sizeCache = null;
function size() {
  if (sizeCache && sizeCache[2] === innerWidth && sizeCache[3] === innerHeight) return sizeCache;
  const r = sizeRaw(); sizeCache = [r[0], r[1], innerWidth, innerHeight]; return sizeCache;
}
function sizeRaw() {
  // 메인·음성(pre)도 캔버스와 같은 기준으로 화면을 채운다:
  // 실제 버튼 바·메시지 높이를 빼고, 칸 수·행 수와 글자 크기를 함께 조정한다
  const bar = document.querySelector('.bar');
  const availW = Math.max(200, innerWidth - 16);
  const availH = Math.max(120, innerHeight - bar.offsetHeight - msg.offsetHeight - 24);
  const _c = document.createElement('canvas').getContext('2d');
  _c.font = BASE_FONT + 'px ui-monospace,Menlo,Consolas,monospace';
  const baseCw = _c.measureText('M').width;
  // 모든 페이지 공통: 실제 렌더 글자 크기는 BASE_FONT 고정, 칸·행 수만 화면에 맞춘다
  // Shared viewport contract (tui.py VIEWPORT_PAD_W/H): usable cells are the
  // full grid minus the padding reserved around it, then clamped to the min.
  const cols = Math.max(SS.minW, Math.floor(availW / baseCw) - SS.padW);
  const rowH = BASE_FONT * 1.2;
  const rows = Math.max(SS.minH, Math.floor(availH / rowH) - SS.padH);
  const ch = rowH;
  const fontSize = BASE_FONT;
  scr.style.fontSize = fontSize + 'px';
  scr.style.lineHeight = ch + 'px';
  scr.style.overflow = 'hidden';
  return [cols, rows];
}

// 스크린세이버는 프레임마다 서버에서 받아 오면 통신·DOM 비용으로 간격이 흔들린다.
// 브라우저 캔버스에서 직접 그려 requestAnimationFrame 주기로 부드럽게 움직인다.

const rgbCache = new Map();
const rgb = c => { const k = c.join(','); if (!rgbCache.has(k)) rgbCache.set(k, 'rgb(' + k + ')'); return rgbCache.get(k); };
let ssStart = performance.now(), headInit = [], headCols = 0;
function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function dispWidth(text) {
  let w = 0;
  for (const c of text) w += /[\u1100-\u115F\u2E80-\uA4CF\uAC00-\uD7A3\uF900-\uFAFF\uFE30-\uFE4F\uFF00-\uFF60\uFFE0-\uFFE6]/.test(c) ? 2 : 1;
  return w;
}
function clipDisp(text, cols) {
  let out = '', w = 0;
  for (const c of text) {
    const cw2 = dispWidth(c);
    if (w + cw2 > cols) break;
    out += c; w += cw2;
  }
  return out;
}
// 프레임을 미리 받아 큐에 쌓고, 표시는 고정 간격으로만 꺼낸다.
// 통신이 잠깐 늦어도 큐가 흡수해서 간격이 흔들리지 않는다.

let term = null;
let lastAnsi = null; // 직전에 그린 프레임(같은 내용이면 다시 쓰지 않는다: 바뀐 값만 리렌더)
function drawAnsi(s) {
  const [w, h] = size();
  if (!term) {
    term = new Terminal({cols: w, rows: h, fontSize: BASE_FONT, fontFamily: 'ui-monospace,Menlo,Consolas,monospace', theme: {background: '#050807', foreground: '#c8f5d2'}, cursorBlink: false, disableStdin: true, scrollback: 0});
    term.open(scr);
    try { term.loadAddon(new WebglAddon.WebglAddon()); } catch (e) { /* WebGL 없으면 기본 렌더러 */ }
  }
  if (term.cols !== w || term.rows !== h) term.resize(w, h);
  if (s !== lastAnsi) {
    lastAnsi = s;
    term.write('\x1b[H' + s.replace(/\n/g, '\r\n'));
  }
  if (view !== 'services' || monLoaded) hideLoading();
}

async function fetcher(gen) {
  if (fetching) return;
  fetching = true;
  while (gen === generation && queue.length < 1) {  // 미리 쌓으면 시계가 낡은 프레임으로 보인다
    try {
      const [w, h] = size();
      const q = new URLSearchParams({view, frame: fetchFrame, w, h, state, rain: rain ? '1' : '0', input: chatInput.value});
      if (view === 'nexus') { if (effNexusMin()) q.set('min', '1'); if (!nexusFocus) q.set('focus', '0'); if (nexusSysMin) q.set('sysmin', '1'); if (nexusChatH != null) q.set('ch', String(nexusChatH)); }
      if (PAGE_VIEWS.includes(view)) q.set('sel', String(clampPageSel()));
      if (view === 'services' && showLogs) q.set('logs', '1');
      if (view === 'scrcpy') q.set('chk', Array.from(scrcpyChecked).join(','));
      if (token) q.set('t', token);
      const r = await fetch('/api/frame?' + q);
      if (r.status === 401) {
        msg.textContent = '인증이 필요합니다. 모니터 페어링 주소(__MONITOR_PORT__)로 먼저 들어온 뒤 포트만 __PORT__로 바꿔 주세요.';
        break;
      }
      const data = await r.json();
      if (gen !== generation) break;
      if (data.btn) nexusBtn = data.btn;
      if (data.sys_btn) nexusSysBtn = data.sys_btn;
      if (data.voice_state) applyServerVoiceState(data.voice_state);
      queue.push({ansi: data.ansi, page: data.page || null});
      fetchFrame += 1;  // 콘솔과 같은 프레임당 1
    } catch (e) {
      msg.textContent = '연결 실패, 다시 시도 중…';
      await new Promise(res => setTimeout(res, 500));
    }
  }
  fetching = false;
  if (gen !== generation) fetcher(generation);  // reset이 세대만 바꾸고 fetcher가 죽어 화면이 멈추는 것 방지
}
function reset() {
  generation++;
  queue = [];
  fetchFrame = 0;
  lastAnsi = null;
  ssStart = performance.now();
  nextShow = ssStart;
  scr.style.display = FRAME_VIEWS.includes(view) ? 'block' : 'none';
  document.getElementById('services').style.display = view === 'services' ? 'block' : 'none';
  document.getElementById('storage').style.display = view === 'storage' ? 'block' : 'none';
  if (view === 'services') {
    if (!monLoaded) showLoading(); else hideLoading();
  } else if (view !== 'nexus') {
    hideLoading();
  }
  if (PAGE_VIEWS.includes(view)) refreshMonitor();
  if (typeof scheduleMonitorRefresh === 'function') scheduleMonitorRefresh();
  if (view === 'storage') refreshRepo(false);
  document.getElementById('m11').style.display = view === 'm11' ? 'block' : 'none';
  if (view === 'm11') refreshM11();
  document.getElementById('settings').style.display = view === 'settings' ? 'block' : 'none';
  if (view === 'settings') refreshSettings();
  document.getElementById('macros').style.display = view === 'macros' ? 'block' : 'none';
  if (view === 'macros') refreshMacros();
  document.getElementById('chat').style.display = view === 'nexus' ? 'block' : 'none';
  document.body.classList.toggle('nexus', view === 'nexus');
  if (view === 'nexus' && nexusFocus) chatInput.focus();
  else if (document.activeElement === chatInput) chatInput.blur();
  if (view === 'nexus') fitChat();
  if (FRAME_VIEWS.includes(view)) fetcher(generation);
}
let nextShow = 0;
// Nexus 채팅창 최소화/복원([_] ↔ [□]·Tab)과 포커스(채팅 입력란) 상태.
// 버튼·채팅 영역 위치는 서버가 tui.py 레이아웃으로 알려준다(nexusBtn)
let nexusMin = false, nexusBtn = null, nexusFocus = true;
// SYS 리소스 패널 최소화/복원([_] ↔ [□], /sys·/리소스) 상태. 위치도 서버(tui.nexus_sys_layout)가 알려준다
let nexusSysMin = false, nexusSysBtn = null;
// Nexus 채팅창 높이(줄, null=자동). tray-config.json tui.chatHeight 정본, /api/settings로 저장한다
let nexusChatH = (SS.chatHeight == null ? null : SS.chatHeight);
let nexusChatDrag = null;
function clampNexusChatH(h, rows) {
  const minH = SS.chatMinH || 4, reserve = SS.chatReserveTop == null ? 6 : SS.chatReserveTop;
  const maxH = Math.max(minH, rows - reserve);
  return Math.max(minH, Math.min(Math.max(minH, Math.round(h)), maxH));
}
function saveNexusChatH() {
  return fetch('/api/settings' + (token ? '?t=' + encodeURIComponent(token) : ''),
    { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ chatHeight: nexusChatH }) })
    .then(r => r.json().catch(() => ({}))).catch(() => null);
}
function nexusBorderHit(e) {
  const c = nexusCell(e);
  if (!c || !nexusBtn || nexusBtn.minimized) return false;
  if (c.row !== nexusBtn.chat_row) return false;
  return !(c.col >= nexusBtn.col && c.col < nexusBtn.col + nexusBtn.w);
}
function toggleNexusSys() {
  if (view !== 'nexus') return;
  nexusSysMin = !nexusSysMin;
  reset();
}
function nexusSysHit(e) {
  const c = nexusCell(e);
  if (!c || !nexusSysBtn) return false;
  return c.row === nexusSysBtn.row && c.col >= nexusSysBtn.col && c.col < nexusSysBtn.col + nexusSysBtn.w;
}
function effNexusMin() {
  // 채팅 입력 포커스가 없으면 자동으로 1줄 바(최소화)로 접힌다.
  return nexusMin || !nexusFocus;
}
function setNexusFocus(on) {
  if (nexusFocus === on && nexusMin === !on) return;
  nexusFocus = !!on;
  nexusMin = !on;
  reset();
}
function toggleNexusMin() {
  if (view !== 'nexus') return;
  nexusMin = !effNexusMin();
  nexusFocus = !nexusMin;
  reset();
}
function nexusCell(e) {
  if (view !== 'nexus') return null;
  const screen = scr.querySelector('.xterm-screen');
  if (!screen) return null;
  const r = screen.getBoundingClientRect(), [w, h] = size();
  if (!r.width || !r.height) return null;
  const col = Math.floor((e.clientX - r.left) / (r.width / w));
  const row = Math.floor((e.clientY - r.top) / (r.height / h));
  if (col < 0 || row < 0 || col >= w || row >= h) return null;
  return {row, col};
}
function nexusHit(e) {
  const c = nexusCell(e);
  if (!c || !nexusBtn) return false;
  return c.row === nexusBtn.row && c.col >= nexusBtn.col && c.col < nexusBtn.col + nexusBtn.w;
}
function nexusInChat(e) {
  const c = nexusCell(e);
  if (!c || !nexusBtn) return false;
  return c.row >= nexusBtn.chat_row && c.row < nexusBtn.height;
}
function display(now) {
  const interval = view === 'nexus' ? SS.frameMs : SS.mainMs;
  if (now >= nextShow - 1) {
    nextShow += interval;
    if (nextShow < now - interval) nextShow = now;
    if (queue.length) {
      const fr = queue.shift();
      if (fr.page) pageMeta = fr.page;
      drawAnsi(fr.ansi);
      shown++;
      fetcher(generation);
    } else if (shown) {
      stalls++;
    }
    if (now - statAt >= 1000) {
      msg.textContent = shown + 'fps' + (stalls ? ' · 멈춤 ' + stalls : '');
      fpsEl.textContent = shown + 'fps';
      shown = 0; stalls = 0; statAt = now;
    }
  }
  requestAnimationFrame(display);
}
