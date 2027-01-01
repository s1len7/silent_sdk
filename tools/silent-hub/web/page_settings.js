// Settings 탭: tray-config.json 단일 정본(테마·음성·화면 전환키·코드레인 기본값·인증)을 편집한다.
async function settingsLogin(body) {
  try {
    const r = await fetch('/api/login', { method: 'POST',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    document.getElementById('setAuthMsg').textContent = r.ok ? '인증됐습니다.' : '인증 실패';
    if (r.ok) { document.getElementById('setUpw').value = ''; document.getElementById('setToken').value = ''; }
  } catch (e) { document.getElementById('setAuthMsg').textContent = '연결 실패'; }
  refreshSettings(); refreshMonitor();
}
async function settingsLogout() {
  try {
    await fetch('/api/logout', { method: 'POST',
      headers: { 'Content-Type': 'application/json' }, body: '{}' });
    document.getElementById('setAuthMsg').textContent = '로그아웃했습니다.';
  } catch (e) { document.getElementById('setAuthMsg').textContent = '연결 실패'; }
  refreshSettings(); refreshMonitor();
}
// 음성 백엔드 전환: GET /api/voice로 상태를 그리고, 클릭 시 POST /api/voice로 배타 전환한다.
let monVoiceData = null, monVoicePending = false, monVoiceError = false;
const monVoiceLabels = { builtin: '내장 음성 (builtin)', glassist: 'GLaSSIST (glassist)' };
function renderVoice() {
  const d = monVoiceData;
  document.querySelectorAll('#setVoice [data-voice]').forEach(btn => {
    const name = btn.dataset.voice;
    const active = !!d && d.backend === name;
    btn.classList.toggle('on', active);
    btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    btn.disabled = !d || monVoicePending || !d.authenticated || active;
  });
  const info = document.getElementById('setVoiceInfo');
  if (!d) {
    info.textContent = monVoiceError ? '음성 백엔드 상태를 불러오지 못했습니다.' : '불러오는 중…';
    return;
  }
  const parts = (d.backends || []).map(b => {
    const flags = [];
    if (!b.configured) flags.push('서비스 미설정');
    flags.push(b.running ? '실행 중' : '중지');
    return b.name + ': ' + (b.service || '-') + ' (' + flags.join(', ') + ')';
  });
  info.textContent = '활성: ' + (monVoiceLabels[d.backend] || d.backend) + ' · ' + parts.join(' · ');
}
async function refreshVoice() {
  if (view !== 'settings') return;
  try {
    const r = await fetch('/api/voice');
    if (!r.ok) throw new Error(r.status);
    monVoiceData = await r.json();
    applyServerVoiceState(monVoiceData.voice_state);
    monVoiceError = false;
  } catch (e) {
    monVoiceData = null; monVoiceError = true;
  }
  renderVoice();
}
async function monVoiceSwitch(backend) {
  if (monVoicePending) return;
  if (!monVoiceData || !monVoiceData.authenticated) {
    msg.textContent = '음성 백엔드 전환은 인증 후 사용할 수 있습니다.';
    return;
  }
  monVoicePending = true;
  const vmsg = document.getElementById('setVoiceMsg');
  vmsg.textContent = (monVoiceLabels[backend] || backend) + ' 전환 중…';
  renderVoice();
  try {
    const r = await fetch('/api/voice', { method: 'POST',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ backend }) });
    const d = await r.json();
    vmsg.textContent = r.ok
      ? (monVoiceLabels[backend] || backend) + '로 전환했습니다.'
      : '전환 실패: ' + (d.error || r.status);
  } catch (e) { vmsg.textContent = '연결 실패'; }
  monVoicePending = false;
  refreshVoice();
  refreshMonitor();
}
document.querySelectorAll('#setVoice [data-voice]').forEach(btn => {
  btn.onclick = () => monVoiceSwitch(btn.dataset.voice);
});
document.getElementById('setLoginBtn').onclick = () => settingsLogin({
  id: document.getElementById('setUid').value,
  password: document.getElementById('setUpw').value });
document.getElementById('setTokenBtn').onclick = () => settingsLogin({
  token: document.getElementById('setToken').value });
document.getElementById('setLogoutBtn').onclick = settingsLogout;
let monUpdAvailable = false;
document.getElementById('monUpdBtn').onclick = async () => {
  const btn = document.getElementById('monUpdBtn');
  const um = document.getElementById('monUpdMsg');
  btn.disabled = true;
  try {
    if (!monUpdAvailable) {
      um.textContent = '확인 중…';
      const r = await fetch('/api/update-check'); const d = await r.json();
      if (!r.ok) { um.textContent = d.error || '확인 실패'; return; }
      document.getElementById('monVer').textContent = (d.running && d.running.label) || '';
      monUpdAvailable = !!d.update_available;
      um.textContent = monUpdAvailable ? '업데이트 있음: ' + ((d.remote && d.remote.label) || '') : '최신 버전';
      btn.textContent = monUpdAvailable ? '업데이트 적용' : '업데이트 확인';
    } else {
      um.textContent = '적용 중…';
      const r = await fetch('/api/update', { method: 'POST',
        headers: { 'Content-Type': 'application/json' }, body: '{}' });
      const d = await r.json();
      um.textContent = r.ok ? (d.message || '적용 완료, 재시작 대기') : (d.error || '업데이트 실패');
      monUpdAvailable = false; btn.textContent = '업데이트 확인';
    }
  } catch (e) { um.textContent = '연결 실패'; }
  btn.disabled = false;
};
// Settings 탭: tray-config.json 단일 정본(테마·음성·화면 전환키·코드레인 기본값·인증)을 편집한다.
var settingsData = null, settingsPending = false;
function renderSettings() {
  var d = settingsData;
  if (!d) return;
  document.querySelectorAll('#setThemes [data-set-theme]').forEach(btn => {
    const active = btn.dataset.setTheme === d.theme;
    btn.classList.toggle('on', active);
    btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    btn.disabled = !d.authenticated || settingsPending || active;
  });
  const pv = document.getElementById('setPrevView');
  const nv = document.getElementById('setNextView');
  if (document.activeElement !== pv) pv.value = (d.keybindings || {}).prevView || '';
  if (document.activeElement !== nv) nv.value = (d.keybindings || {}).nextView || '';
  const rb = document.getElementById('setRain');
  rb.textContent = '코드레인 기본값: ' + (d.rain ? '켜짐' : '꺼짐');
  rb.setAttribute('aria-pressed', d.rain ? 'true' : 'false');
  rb.className = d.rain ? 'on' : '';
  rb.disabled = !d.authenticated || settingsPending;
  document.getElementById('setKeysSave').disabled = !d.authenticated || settingsPending;
  document.getElementById('setAuthState').textContent = d.authenticated ? '인증됨' : '인증되지 않음 — 조회만 가능합니다.';
  document.getElementById('setLogin').hidden = !!d.authenticated;
  document.getElementById('setLogoutBtn').hidden = !d.authenticated;
}
async function refreshSettings() {
  if (view !== 'settings') return;
  refreshVoice();
  try {
    const r = await fetch('/api/settings' + (token ? '?t=' + encodeURIComponent(token) : ''));
    if (!r.ok) throw new Error(r.status);
    settingsData = await r.json();
  } catch (e) {
    if (!settingsData) document.getElementById('setAuthState').textContent = '설정을 불러오지 못했습니다 — 인증 후 사용할 수 있습니다.';
  }
  renderSettings();
}
async function postSettings(payload, label) {
  settingsPending = true;
  renderSettings();
  let ok = null;
  try {
    const r = await fetch('/api/settings' + (token ? '?t=' + encodeURIComponent(token) : ''),
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
    const d = await r.json();
    if (!r.ok) { document.getElementById(label).textContent = d.error || '저장 실패'; }
    else {
      settingsData = d;
      SS.themeName = d.theme;
      if (d.palette) SS.themePalette = d.palette;
      applyThemePalette(SS.themePalette);
      SS.rain = d.rain;
      Object.assign(KEYBINDINGS, d.keybindings || {});
      themeSel.value = d.theme;
      ok = d;
    }
  } catch (e) { document.getElementById(label).textContent = '연결 실패'; }
  settingsPending = false;
  renderSettings();
  return ok;
}
document.querySelectorAll('#setThemes [data-set-theme]').forEach(btn => {
  btn.onclick = async () => {
    const d = await postSettings({ theme: btn.dataset.setTheme }, 'setThemeMsg');
    if (d) { document.getElementById('setThemeMsg').textContent = '테마: ' + d.theme; reset(); }
  };
});
document.getElementById('setKeysSave').onclick = async () => {
  const prevView = document.getElementById('setPrevView').value.trim();
  const nextView = document.getElementById('setNextView').value.trim();
  const d = await postSettings({ keybindings: { prevView, nextView } }, 'setKeysMsg');
  if (d) document.getElementById('setKeysMsg').textContent = '저장: ' + d.keybindings.prevView + ' / ' + d.keybindings.nextView;
};
document.getElementById('setRain').onclick = async () => {
  const want = !(settingsData && settingsData.rain);
  const d = await postSettings({ rain: want }, 'setRainMsg');
  if (d) {
    rain = d.rain;
    document.getElementById('rain').classList.toggle('on', rain);
    document.getElementById('setRainMsg').textContent = '코드레인 기본값: ' + (d.rain ? '켜짐' : '꺼짐');
  }
};
setInterval(() => { if (!document.hidden) refreshSettings(); }, 5000);
