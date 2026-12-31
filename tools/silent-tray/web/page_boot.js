// Monitor의 TUI 제어: 서비스 목록에서 j/k 선택, Enter 켜기/끄기
addEventListener('keydown', e => {
  if (view !== 'main' || !tuiServices.length) return;
  if (isTypingTarget(e.target)) return;
  if (e.key === 'j' || e.key === 'ArrowDown') { tuiSel = Math.min(tuiServices.length - 1, tuiSel + 1); renderMonitor(); }
  else if (e.key === 'k' || e.key === 'ArrowUp') { tuiSel = Math.max(0, tuiSel - 1); renderMonitor(); }
  else if (e.key === 'Enter') {
    const sv = tuiServices[tuiSel];
    if (!tuiAuth) { msg.textContent = '인증 필요: Settings 탭에서 로그인'; return; }
    if (!sv.alive || confirm(sv.name + ' 끌까요?')) monAct(sv.name, sv.alive ? 'stop' : 'start');
  }
});

applyThemePalette(SS.themePalette);
requestAnimationFrame(display);
