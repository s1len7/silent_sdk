// 탭이 숨겨지면 폴링·그리기 타이머를 모두 멈추고, 다시 보이면 즉시 1회 갱신한 뒤
// 주기 폴링을 재개한다(page_monitor.js의 숨김 탭 폴링 중지와 같은 규칙).
const visiblePollers = [];
function startVisiblePoll(fn, ms) {
  const poller = { fn, timer: null };
  poller.schedule = () => {
    if (poller.timer) clearTimeout(poller.timer);
    if (document.hidden) { poller.timer = null; return; }
    poller.timer = setTimeout(() => {
      poller.timer = null;
      if (document.hidden) return;
      fn();
      poller.schedule();
    }, ms);
  };
  visiblePollers.push(poller);
  poller.schedule();
}
function stopHiddenPolls() {
  for (const poller of visiblePollers) {
    if (poller.timer) { clearTimeout(poller.timer); poller.timer = null; }
  }
}
function refreshPollsOnVisible() {
  if (document.hidden) { stopHiddenPolls(); return; }
  for (const poller of visiblePollers) { poller.fn(); poller.schedule(); }
}
document.addEventListener('visibilitychange', refreshPollsOnVisible);

document.querySelectorAll('[data-view]').forEach(b => b.onclick = () => {
  view = b.dataset.view;
  if (view === 'nexus') { nexusMin = false; nexusFocus = true; }  // 넥서스 진입 기본: 채팅 포커스
  document.querySelectorAll('[data-view]').forEach(x => x.classList.toggle('on', x === b));
  reset();
});
document.getElementById('rain').onclick = (e) => {
  rain = !rain; e.target.classList.toggle('on', rain);
  reset();
};
document.getElementById('drift').onclick = (e) => {
  drift = !drift; e.target.classList.toggle('on', drift);
};
document.getElementById('drift').classList.toggle('on', drift);
// 테마: TUI와 같은 tray-config.json(tui.theme) 단일 정본. 바꾸면 서버에 저장하고 즉시 재렌더한다.
const themeSel = document.getElementById('themeSel');
(SS.themeNames || []).forEach(name => {
  const o = document.createElement('option');
  o.value = name; o.textContent = (SS.themeLabels && SS.themeLabels[name]) || name;
  themeSel.appendChild(o);
});
themeSel.value = SS.themeName || (SS.themeNames||[])[0];
themeSel.onchange = async () => {
  const want = themeSel.value;
  try {
    const r = await fetch('/api/theme' + (token ? '?t=' + encodeURIComponent(token) : ''),
                          { method: 'POST', headers: {'Content-Type': 'application/json'},
                            body: JSON.stringify({ theme: want }) });
    const d = await r.json();
    if (!r.ok) { msg.textContent = d.error || '테마 변경 실패'; themeSel.value = SS.themeName || (SS.themeNames||[])[0]; return; }
    SS.themeName = d.theme;
    if (d.palette) SS.themePalette = d.palette;
    applyThemePalette(SS.themePalette);
    msg.textContent = '테마: ' + d.theme;
    if (settingsData) { settingsData.theme = d.theme; if (view === 'settings') renderSettings(); }
    reset();
  } catch (e) {
    msg.textContent = '테마 변경 실패';
    themeSel.value = SS.themeName || (SS.themeNames||[])[0];
  }
};
let ttsOn = false;
document.getElementById('mic').onclick = (e) => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { msg.textContent = '이 브라우저는 음성 인식을 지원하지 않습니다'; return; }
  const rec = new SR();
  rec.lang = 'ko-KR';
  rec.onstart = () => { localVoiceBusy = true; setState('LISTENING'); e.target.classList.add('on'); };
  rec.onresult = (ev) => {
    chatInput.value = ev.results[0][0].transcript;
    sendChat();
  };
  rec.onerror = () => { localVoiceBusy = false; setState('IDLE'); e.target.classList.remove('on'); };
  rec.onend = () => { localVoiceBusy = false; e.target.classList.remove('on'); if (state === 'LISTENING') setState('IDLE'); };
  rec.start();
};
document.getElementById('tts').onclick = (e) => {
  ttsOn = !ttsOn; e.target.classList.toggle('on', ttsOn);
  if (!ttsOn && window.speechSynthesis) speechSynthesis.cancel();
};
function speak(text) {
  if (!ttsOn || !window.speechSynthesis) return;
  const u = new SpeechSynthesisUtterance(text);
  u.lang = 'ko-KR';
  u.onend = () => setState('IDLE');
  u.onerror = () => setState('IDLE');
  speechSynthesis.cancel();
  speechSynthesis.speak(u);
}

// Nexus 채팅 DOM 기록: 첫 로딩은 영속 로그(GET /api/chat)를 읽어 채우고, 전송은 POST /api/chat을 쓴다
const chatLog = document.getElementById('chatLog');
const chatInput = document.getElementById('chatInput');
function drawChatFrame() {
  const w = Math.max(20, Math.floor((document.getElementById('chat').clientWidth - 20) / 7.2) - 20);
  document.getElementById('chatTop').textContent = '┌─ silent-hub chat ' + '─'.repeat(w + 200) + '┐';
  document.getElementById('chatBottom').textContent = '└' + '─'.repeat(w + 218) + '┘';
}
addEventListener('resize', drawChatFrame); drawChatFrame(); startVisiblePoll(drawChatFrame, 1000);
function fitChat() {
  const h = Math.floor(innerHeight * 0.24);
  document.getElementById('chat').style.height = h + 'px';
  chatLog.style.height = (h - 84) + 'px';
}
function chatAdd(cls, who, text, ts) {
  const d = ts ? new Date(Number(ts) * 1000) : new Date(), pad = n => String(n).padStart(2, '0');
  const el = document.createElement('div');
  el.className = cls;
  el.innerHTML = '<span class="mSys">[' + pad(d.getHours()) + ':' + pad(d.getMinutes()) + ']</span> <b>' +
                 esc(String(who)) + '</b> ' + esc(String(text == null ? '' : text));
  chatLog.appendChild(el);
  chatLog.scrollTop = chatLog.scrollHeight;
  return el;
}
let chatSeeded = false;
function chatEntryClass(entry) {
  if (entry.role === 'user') return 'mUser';
  if (entry.role === 'assistant') return 'mBot';
  return 'mSys';
}
function chatEntryWho(entry) {
  if (entry.role === 'user') return 'silent>';
  if (entry.role === 'assistant') return (entry.who || 'agent-bridge') + '>';
  return entry.who || 'sys';
}
async function seedChat() {
  if (chatSeeded) return; chatSeeded = true;
  try {
    const r = await fetch('/api/chat?limit=' + (SS.chatMax || 100) + (token ? '&t=' + encodeURIComponent(token) : ''));
    const d = await r.json();
    const entries = (r.ok && d.entries) ? d.entries : [];
    if (!entries.length) {
      chatAdd('mSys', 'sys', 'agent-bridge(junie)에 연결됐습니다.');
      return;
    }
    for (const e of entries) chatAdd(chatEntryClass(e), chatEntryWho(e), e.text, e.ts);
  } catch (err) {
    chatAdd('mSys', 'sys', 'agent-bridge(junie)에 연결됐습니다.');
  }
}
async function sendChat() {
  const text = chatInput.value.trim();
  if (!text) return;
  chatInput.value = '';
  chatAdd('mUser', 'silent>', text);
  setState('PROCESSING');
  const el = chatAdd('mBot', 'agent-bridge.local/junie-lite>', '생각 중…');
  try {
    const r = await fetch('/api/chat', { method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text }) });
    const d = await r.json();
    if (r.ok && d.model) el.querySelector('b').textContent = d.model + '>';
    el.lastChild.textContent = r.ok ? d.reply : ('오류: ' + (d.error || r.status));
    if (r.ok && ttsOn) { setState('SPEAKING'); speak(d.reply); }
    else setState('IDLE');
  } catch (e) { el.lastChild.textContent = '연결 실패'; setState('IDLE'); }
  chatLog.scrollTop = chatLog.scrollHeight;
}
chatInput.addEventListener('keydown', e => {
  e.stopPropagation();
  if (e.key === 'Tab' && view === 'nexus') { e.preventDefault(); toggleNexusMin(); return; }
  if (e.key === 'Enter') {
    const cmd = chatInput.value.trim().toLowerCase();
    if (view === 'nexus' && (cmd === '/monitor' || cmd === '/mon' || cmd === '/모니터')) {
      chatInput.value = ''; setView('services'); return;
    }
    if (view === 'nexus' && (cmd === '/rain' || cmd === '/레인')) {
      chatInput.value = ''; document.getElementById('rain').click(); return;
    }
    if (view === 'nexus' && (cmd === '/storage' || cmd === '/용량' || cmd === '/repo' || cmd === '/disk' || cmd === '/디스크')) {
      chatInput.value = ''; setView('storage'); return;
    }
    if (view === 'nexus' && (cmd === '/sys' || cmd === '/리소스')) {
      chatInput.value = ''; toggleNexusSys(); return;
    }
    const parts = cmd.split(/\s+/);
    if (view === 'nexus' && (parts[0] === '/height' || parts[0] === '/높이')) {
      chatInput.value = '';
      const arg = parts[1] || '';
      if (arg === 'auto' || arg === 'reset') {
        nexusChatH = null; saveNexusChatH(); reset(); msg.textContent = '';
      } else {
        const n = Number(arg);
        if (arg && Number.isInteger(n) && n >= (SS.chatMinH || 4)) {
          nexusChatH = n; saveNexusChatH(); reset();
        } else {
          msg.textContent = '사용법: /height <' + (SS.chatMinH || 4) + ' 이상 정수> · /height auto';
        }
      }
      return;
    }
    if (view === 'nexus' && (parts[0] === '/theme' || parts[0] === '/테마')) {
      chatInput.value = '';
      const want = parts[1] || '';
      if ((SS.themeNames || []).includes(want)) { themeSel.value = want; themeSel.onchange(); }
      else msg.textContent = '테마: ' + (SS.themeNames || []).join(', ') + ' (/theme <이름>)';
      return;
    }
    sendChat();
  }
});
addEventListener('resize', () => { if (view === 'nexus') fitChat(); });
seedChat();
chatInput.focus();
// OpenUltron 채팅 실시간 반영: 기록을 2초마다 확인해 새 항목만 붙인다.
const ultronSeen = new Set();
let ultronFirst = false;
async function pollUltron() {
  try {
    const r = await fetch('/api/ultron/history');
    const d = await r.json();
    for (const e of (d.entries || [])) {
      if (ultronSeen.has(e.id)) continue;
      ultronSeen.add(e.id);
      if (ultronFirst) continue;
      chatAdd(e.role === 'user' ? 'mUser' : 'mBot',
              e.role === 'user' ? 'silent>' : 'openultron>', e.text);
    }
    ultronFirst = false;
  } catch (err) { /* OpenUltron 꺼짐: 조용히 넘어간다 */ }
}
startVisiblePoll(pollUltron, 2000);
pollUltron();
// HA Assist 채팅 실시간 반영: 로그북을 5초마다 확인해 새 항목만 붙인다.
const haSeen = new Set();
let haFirst = false;
async function pollHa() {
  try {
    const r = await fetch('/api/ha/history');
    const d = await r.json();
    for (const e of (d.entries || [])) {
      if (haSeen.has(e.id)) continue;
      haSeen.add(e.id);
      if (haFirst) continue;
      chatAdd(e.role === 'user' ? 'mUser' : 'mBot', e.role === 'user' ? 'silent>' : 'ha-assist>', e.text);
    }
    haFirst = false;
  } catch (err) { /* HA 꺼짐: 조용히 넘어간다 */ }
}
startVisiblePoll(pollHa, 5000);
pollHa();

// 키보드: 콘솔과 같은 키 (Space 상태전환, 1~5 화면 전환, r 레인, Esc 메인, f 전체화면)
const STATES = SS.states;
const VIEWS = SS.views;
const SERVER_VOICE_STATES = ['IDLE', 'LISTENING', 'PROCESSING'];
let localVoiceBusy = false;  // 웹 자체 마이크 사용 중에는 서버 voice_state로 덮어쓰지 않는다
let manualStateUntil = 0;    // 키보드·휠로 고른 상태는 잠시 유지한다
function setView(v) { document.querySelector('[data-view="' + v + '"]').click(); }
function setState(v) { state = v; reset(); }
function setStateManual(v) { manualStateUntil = performance.now() + 5000; setState(v); }
// 서버 공통 voice_state(30초 지나면 IDLE)를 화면 상태에 반영한다. reset 없이 다음 프레임부터 적용.
function applyServerVoiceState(v) {
  if (!SERVER_VOICE_STATES.includes(v)) return;
  if (localVoiceBusy || state === 'SPEAKING') return;
  if (performance.now() < manualStateUntil) return;
  state = v;
}
// 화면 전환키 설정(tray-config.json tui.keybindings — TUI와 같은 단일 정본)
const KEYBINDINGS = SS.keybindings || {};
const KEY_EVENT_NAMES = {
  left: 'ArrowLeft', right: 'ArrowRight', up: 'ArrowUp', down: 'ArrowDown',
  esc: 'Escape', escape: 'Escape', enter: 'Enter', tab: 'Tab', backspace: 'Backspace',
  space: ' ', pageup: 'PageUp', pagedown: 'PageDown', home: 'Home', end: 'End', delete: 'Delete'
};
// 설정 키 이름(left 등)을 브라우저 KeyboardEvent.key(ArrowLeft 등)로 옮기는 매핑 헬퍼
function toEventKey(name) {
  const raw = String(name == null ? '' : name).trim();
  if (!raw) return '';
  return KEY_EVENT_NAMES[raw.toLowerCase()] || raw;
}
function isTypingTarget(el) {
  if (!el) return false;
  const tag = el.tagName ? el.tagName.toLowerCase() : '';
  return tag === 'input' || tag === 'textarea' || el.isContentEditable === true;
}
function matchesBinding(e, name) {
  const want = toEventKey(name);
  if (!want) return false;
  if (e.key === want) return true;
  return want.length === 1 && e.key.toLowerCase() === want.toLowerCase();
}
// 상단 탭(data-view)을 설정된 이전/다음 화면키로 순환 전환한다.
function cycleView(step) {
  const tabs = Array.from(document.querySelectorAll('.bar [data-view]'));
  if (!tabs.length) return;
  const idx = tabs.findIndex(b => b.dataset.view === view);
  const target = tabs[(idx < 0 ? 0 : idx + step + tabs.length) % tabs.length];
  const next = target && target.dataset.view;
  if (!next) return;
  view = next;
  // 전환키로 Nexus에 돌아오면 포커스가 없어 1줄 바로 자동 접힌다(←/→로 계속 순환 가능)
  if (view === 'nexus') { nexusMin = true; nexusFocus = false; }
  tabs.forEach(x => x.classList.toggle('on', x === target));
  reset();
}
addEventListener('keydown', e => {
  if (e.key === 'Tab' && view === 'nexus') { e.preventDefault(); toggleNexusMin(); return; }
  if (view === 'nexus' && !isTypingTarget(e.target) && (e.key === 'Enter' || e.key === '/')) {
    e.preventDefault();
    if (e.key === '/') chatInput.value = '/';
    nexusMin = false; nexusFocus = true; reset();
    chatInput.focus();
    return;
  }
  if (view === 'm11' && !isTypingTarget(e.target)) {
    if (e.key === 'Tab') { e.preventDefault(); m11SwitchPanel(); return; }
    if (m11Key(e)) return;
  }
  const typing = isTypingTarget(e.target) || isTypingTarget(document.activeElement);
  if (!isTypingTarget(e.target) && !isTypingTarget(document.activeElement)) {
    if (matchesBinding(e, KEYBINDINGS.prevView)) { e.preventDefault(); cycleView(-1); return; }
    if (matchesBinding(e, KEYBINDINGS.nextView)) { e.preventDefault(); cycleView(1); return; }
  }
  if (typing) return;
  if (PAGE_VIEWS.includes(view) && !typing) {
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if (k === 'w' || k === 'k' || k === 'ArrowUp') { e.preventDefault(); pageStep(-1); reset(); return; }
    if (k === 's' || k === 'j' || k === 'ArrowDown') { e.preventDefault(); pageStep(1); reset(); return; }
    if (e.key === 'Enter') { e.preventDefault(); pageEnter(); return; }
    if (view === 'services') {
      if (k === 'l') { e.preventDefault(); showLogs = !showLogs; reset(); return; }
      if (k === 'd') { e.preventDefault(); setView('storage'); return; }
    }
    if (view === 'scrcpy') {
      if (e.key === ' ') { e.preventDefault(); pageScrcpyKey('space'); return; }
      if (k === 'a') { e.preventDefault(); pageScrcpyKey('a'); return; }
      if (k === 'r') { e.preventDefault(); pageScrcpyKey('r'); return; }
      if (k === 'p') { e.preventDefault(); pageScrcpyPair(); return; }
    }
  }
  if (e.key === ' ') { e.preventDefault(); setStateManual(STATES[(STATES.indexOf(state) + 1) % STATES.length]); }
  else if (e.key >= '1' && e.key <= String(VIEWS.length)) setView(VIEWS[Number(e.key) - 1]);
  else if (e.key === 'r' || e.key === 'R') document.getElementById('rain').click();
  else if ((e.key === 'm' || e.key === 'M') && view === 'nexus' && !nexusFocus) setView('services');
  else if ((e.key === 'd' || e.key === 'D') && view === 'services') setView('storage');
  else if (e.key === 'Escape') setView('services');
  else if (e.key === 'f' || e.key === 'F') document.documentElement.requestFullscreen?.();
});
// 마우스: Nexus에서는 [_]/[□]=최소화·복원, 채팅창 안=포커스, 바깥=포커스 해제, 더블클릭=전체화면, 휠=상태 전환
for (const el of [scr]) {
  el.addEventListener('click', e => {
    if (el === scr && view === 'nexus') {
      if (nexusSysHit(e)) { toggleNexusSys(); return; }
      if (nexusHit(e)) { toggleNexusMin(); return; }
      if (nexusInChat(e)) {
        setNexusFocus(true);  // 접힌 1줄 바를 눌러도 펼침+포커스
        return;
      }
      setNexusFocus(false);   // 바깥 클릭 → 포커스 해제 + 1줄 바 자동 접힘
      return;
    }
  });
  el.addEventListener('dblclick', () => document.documentElement.requestFullscreen?.());
  el.addEventListener('wheel', e => {
    e.preventDefault();
    const d = e.deltaY > 0 ? 1 : -1;
    setStateManual(STATES[(STATES.indexOf(state) + d + STATES.length) % STATES.length]);
  }, {passive: false});
}
// Nexus 채팅창 경계선 드래그: 누른 채 움직이면 높이를 실시간 갱신, 떼면 tray-config.json에 저장
scr.addEventListener('pointerdown', e => {
  if (view !== 'nexus' || e.button !== 0 || !nexusBorderHit(e)) return;
  e.preventDefault();
  nexusChatDrag = { height: nexusBtn.height };
  try { scr.setPointerCapture?.(e.pointerId); } catch (err) { /* 포인터 캡처 미지원 */ }
});
scr.addEventListener('pointermove', e => {
  if (!nexusChatDrag) return;
  const c = nexusCell(e);
  if (!c) return;
  const h = clampNexusChatH(nexusChatDrag.height - c.row, nexusChatDrag.height);
  if (h !== nexusChatH) { nexusChatH = h; queue = []; }
});
function endNexusChatDrag() {
  if (!nexusChatDrag) return;
  nexusChatDrag = null;
  saveNexusChatH();
  reset();
}
scr.addEventListener('pointerup', endNexusChatDrag);
scr.addEventListener('pointercancel', endNexusChatDrag);
