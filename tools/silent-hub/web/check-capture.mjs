// 헤드리스 Chrome을 실제 시간으로 기다려 캡처·점검한다.
// 가상 시간 모드(--virtual-time-budget)는 fetch를 멈춰 로딩 화면만 찍히므로 쓰지 않는다.
// 사용: node tools/silent-hub/web/check-capture.mjs [services|storage|screensaver|chat|nexus|visualizer|all] [--port 8777]
// 폰 크기: WIN_SIZE=390,844 환경변수로 실행한다.
// all이면 세 화면의 표시 내용을 검사하고 실패 시 종료 코드 1.
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
const here = dirname(fileURLToPath(import.meta.url));
const chromeCandidates = [
  process.env.PROGRAMFILES && join(process.env.PROGRAMFILES, 'Google', 'Chrome', 'Application', 'chrome.exe'),
  process.env['PROGRAMFILES(X86)'] && join(process.env['PROGRAMFILES(X86)'], 'Google', 'Chrome', 'Application', 'chrome.exe'),
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
];
const chromePath = process.env.CHROME_PATH || chromeCandidates.find(p => p && existsSync(p));
if (!chromePath) {
  console.error('Chrome not found: set CHROME_PATH to a Chrome/Chromium executable');
  process.exit(1);
}
const view = process.argv[2] || 'all';
const portIdx = process.argv.indexOf('--port');
const port = portIdx >= 0 ? process.argv[portIdx + 1] : '8777';
const winSize = process.env.WIN_SIZE || '908,512';
const chrome = spawn(chromePath, [
  '--headless=new', '--disable-gpu', '--no-first-run',
  '--user-data-dir=' + join(here, '..', '..', '..', 'tmp', 'chrome-cdp-profile'),
  '--remote-debugging-port=9223', '--window-size=' + winSize, 'about:blank',
], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const checks = {
  services: `document.getElementById('scr').textContent.includes('서비스 제어') && document.getElementById('services').style.display !== 'none'`,
  storage: `document.getElementById('storage').style.display !== 'none' && document.getElementById('repoList').textContent.length > 0`,
  // 스크린세이버에 시계·상태 줄('● ')이 그려졌는지 확인한다(오브 없이 코드레인만)
  screensaver: `document.getElementById('scr').textContent.includes('● ')`,
  chat: `document.getElementById('chatLog').textContent.includes('agent-bridge')`,
  nexus: `document.getElementById('chatLog').textContent.includes('agent-bridge') && document.getElementById('scr').textContent.includes('● ')`,
  ssh: `document.body.textContent.includes('SSH')`,
  tasks: `document.body.textContent.includes('Tasks')`,
  agents: `document.body.textContent.includes('Agents')`,
  visualizer: `(() => { const cv = document.getElementById('cv');
    const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data;
    let lit = 0; for (let i = 0; i < d.length; i += 16) if (d[i + 1] > 40) lit++;
    return lit > 500; })()`,
};
let failed = 0;
try {
  let targets;
  for (let i = 0; i < 50; i++) {
    try { targets = await (await fetch('http://127.0.0.1:9223/json/list')).json(); break; }
    catch { await sleep(200); }
  }
  const page = targets.find(t => t.type === 'page');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise(r => ws.onopen = r);
  let id = 0; const pending = new Map();
  ws.onmessage = e => { const m = JSON.parse(e.data); if (pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } };
  const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  await send('Page.enable');
  for (const v of (view === 'all' ? Object.keys(checks) : [view])) {
    await send('Page.navigate', { url: `http://127.0.0.1:${port}/tui?view=${v}` });
    await sleep(3000);
    const ev = await send('Runtime.evaluate', { expression: checks[v], returnByValue: true });
    const ok = ev.result && ev.result.result && ev.result.result.value === true;
    console.log(`capture check ${v}: ${ok ? 'OK' : 'FAIL'}`);
    if (!ok) failed++;
    const geo = await send('Runtime.evaluate', { expression: `JSON.stringify({iw:innerWidth,ih:innerHeight,bar:document.querySelector('.bar').offsetHeight,msg:document.getElementById('msg').offsetHeight,cv:document.getElementById('cv').getBoundingClientRect().toJSON(),chat:document.getElementById('chat').getBoundingClientRect().toJSON()})`, returnByValue: true });
    console.log('geometry', v, geo.result?.result?.value);
    const shot = await send('Page.captureScreenshot', { format: 'png' });
    const outDir = join(here, '..', '..', '..', 'tmp'); mkdirSync(outDir, { recursive: true });
    writeFileSync(join(outDir, `tui-web-cdp-${v}.png`), Buffer.from(shot.result.data, 'base64'));
  }
  ws.close();
} finally { chrome.kill(); }
process.exit(failed ? 1 : 0);
