# 포트 대장

`tools/`와 `devices/`가 직접 열거나 노출하는 수신 TCP/UDP 포트의 정본이다.

- 새 서비스를 붙이거나 포트를 바꾸기 전에 이 표에서 겹침을 확인한다.
- 포트를 바꾸면 원본 파일과 이 표를 같은 변경에서 함께 고친다.
- 같은 번호가 다른 장비에 따로 있는 것은 충돌이 아니다. 한 장비(또는 한 호스트) 안에서 겹치는 것만 [충돌·불일치](#충돌불일치)에 적는다.
- OS가 정한 기본 포트(SSH 22, DSM 5000·5001 등)와 외부 SaaS 주소는 저장소가 값을 정한 경우가 아니면 넣지 않는다.
- `Source file`의 줄 번호는 이 표를 처음 만들 때의 기준이다. 코드가 바뀌면 함께 갱신한다.

## 수신·노출 포트

| Port | Service | Device/Scope | Protocol/Binding | Source file |
| ---: | --- | --- | --- | --- |
| 22 | OpenSSH Server (방화벽 허용) | generic-windows | TCP · 인바운드 22 | `devices/generic-windows/scripts/setup-openssh-server.ps1:264` |
| 53 | AdGuard Home (DNS) | ds218plus (NAS) | TCP·UDP · 0.0.0.0 | `devices/ds218plus/projects/adguardhome/compose.yaml:7` |
| 80 | Caddy 역방향 프록시 (HTTP) | silent-oracle-1 | TCP · 0.0.0.0 | `devices/silent-oracle-1/projects/caddy/compose.yaml:7` |
| 443 | Caddy 역방향 프록시 (HTTPS) | silent-oracle-1 | TCP · 0.0.0.0 | `devices/silent-oracle-1/projects/caddy/compose.yaml:8` |
| 1514 | Vector (syslog 수집) | ds218plus (NAS) | UDP · 0.0.0.0 | `devices/ds218plus/projects/grafana/compose.yaml:8` |
| 1880 | Node-RED | ds218plus (NAS) | TCP · 0.0.0.0 | `devices/ds218plus/projects/node-red/compose.yaml:7` |
| 1883 | Eclipse Mosquitto (MQTT) | ds218plus (NAS) | TCP · 0.0.0.0 | `devices/ds218plus/projects/home-assistant/compose.yaml:79` |
| 2222 | UPnP SSH 포워딩 (외부 2222 → PC 22) | generic-windows (공유기, opt-in) | TCP · 외부 포트포워딩 | `devices/generic-windows/scripts/setup-upnp-ssh.ps1:27` |
| 2223 | Forgejo SSH | ds218plus (NAS) | TCP · 0.0.0.0 | `devices/ds218plus/projects/forgejo/compose.yaml:12` |
| 2375 | docker-socket-proxy | ds218plus (NAS) | TCP · 127.0.0.1 | `devices/ds218plus/projects/phonebox/compose.yaml:61` |
| 3000 | AdGuard Home 웹 | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/adguardhome/compose.yaml:9` |
| 3000 | Metabase | b150m-am2 (ubuntu-docker VM) | HTTP · 0.0.0.0 | `devices/b150m-am2/vm/ubuntu-docker/projects/metabase/compose.yaml:9` |
| 3001 | FreeLLMAPI | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/home-assistant/compose.yaml:107` |
| 3001 | Uptime Kuma | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/uptime-kuma/compose.yaml:9` |
| 3001 | FreeLLMAPI | 데스크톱 | HTTP · 127.0.0.1 | `devices/desktop/docker/freellmapi/docker-compose.yml:17` |
| 3100 | Loki | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/grafana/compose.yaml:18` |
| 3389 | 원격 데스크톱 (RDP) | generic-windows | TCP · 3389 | `devices/generic-windows/scripts/setup-rdp.ps1:76` |
| 4443 | nginx-proxy-manager (HTTPS) | ds218plus (NAS) | TCP · 0.0.0.0 | `devices/ds218plus/projects/nginx-proxy-manager/compose.yaml:10` |
| 6052 | ESPHome 대시보드 | ds218plus (NAS) | TCP · 0.0.0.0 (host) | `devices/ds218plus/projects/home-assistant/compose.yaml:91` |
| 6054 | GLaSSIST ESPHome | 데스크톱 | TCP · 인바운드 (방화벽 Any) | `devices/desktop/scripts/setup-glassist.ps1:8` |
| 6789 | MMPM 로그 뷰어 (Socket.IO) | pi4-display | TCP · 0.0.0.0 | `devices/pi4-display/docker/magic_mirror/docker-compose.yml:46` |
| 6873 | silent-inbox 외부 HTTPS (DSM 역방향 프록시) | ds218plus (NAS) | HTTPS · 외부 6873 → localhost 6874 | `devices/ds218plus/projects/silent-inbox/README.md:7` |
| 6874 | silent-inbox 서버 | ds218plus (NAS) | HTTP · 127.0.0.1 | `devices/ds218plus/projects/silent-inbox/server.py:754` |
| 7799 | Freebuff-OWUI 브리지 (agent-bridge freebuff 어댑터) | 데스크톱 | HTTP · 127.0.0.1 | `tools/silent-hub/agent-bridge/freebuff-bridge.cmd:5` |
| 7890 | MMPM 웹 UI | pi4-display | HTTP · 0.0.0.0 | `devices/pi4-display/docker/magic_mirror/docker-compose.yml:45` |
| 8000 | OpenUltron 서버 | 데스크톱 | HTTP · 127.0.0.1 | `devices/desktop/scripts/setup-openultron.ps1:15` |
| 8000 | Portainer Edge Agent 터널 | ds218plus (NAS) | TCP · 0.0.0.0 | `devices/ds218plus/projects/portainer/compose.yaml:7` |
| 8000 | Portainer Edge Agent 터널 | pi5 | TCP · 0.0.0.0 | `devices/pi5/docker/portainer/docker-compose.yml:11` |
| 8080 | nginx-proxy-manager (HTTP) | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/nginx-proxy-manager/compose.yaml:8` |
| 8080 | MagicMirror 웹 서버 | pi4-display | HTTP · 0.0.0.0 (host) | `devices/pi4-display/docker/magic_mirror/data/config/config.js:12` |
| 8080 | ultrafeeder tar1090 지도 | pi4-2gb | HTTP · 0.0.0.0 | `devices/pi4-2gb/docker/flight_feeder/docker-compose.yml:14` |
| 8080 | Local API Server (앱 설정) | sm-a256n | HTTP · LAN | `devices/sm-a256n/README.md:78` |
| 8081 | piaware SkyAware | pi4-2gb | HTTP · 0.0.0.0 | `devices/pi4-2gb/docker/flight_feeder/docker-compose.yml:47` |
| 8082 | Codyssey 프록시 (Claude Code 게이트웨이) | 데스크톱 · imac-27-2019 | HTTP · localhost | `tools/codyssey/codyssey-proxy/.env.example:19` |
| 8095 | Music Assistant | ds218plus (NAS) | HTTP · 0.0.0.0 (host) | `devices/ds218plus/README.md:44` |
| 8123 | Home Assistant | ds218plus (NAS) | HTTP · 0.0.0.0 (host) | `devices/ds218plus/projects/home-assistant/compose.yaml:5` |
| 8181 | nginx-proxy-manager 관리 화면 | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/nginx-proxy-manager/compose.yaml:9` |
| 8200 | Duplicati | pi4-display | HTTP · 0.0.0.0 | `devices/pi4-display/docker/duplicati/docker-compose.yml:10` |
| 8554 | Frigate RTSP | ds218plus (NAS) | TCP · 0.0.0.0 | `devices/ds218plus/projects/frigate/compose.yaml:9` |
| 8555 | Frigate WebRTC | ds218plus (NAS) | TCP·UDP · 0.0.0.0 | `devices/ds218plus/projects/frigate/compose.yaml:10` |
| 8765 | PhoneBox 설정 페이지 | 데스크톱 | HTTP · 로컬 (localhost) | `devices/desktop/phonebox/config.json:28` |
| 8765 | PhoneBox 프록시 (보기 전용) | ds218plus (NAS) | HTTP · `<LAN_IP>:8765` | `devices/ds218plus/projects/phonebox/proxy/etc/nginx/templates/default.conf.template:6` |
| 8766 | PhoneBox LAN 서버 (폰 Wi-Fi) | 데스크톱 | TCP · 방화벽 LocalSubnet, 8765–8766 예약 | `devices/desktop/phonebox/config.json:121` |
| 8766 | GLaSSIST 애니메이션 WebSocket | 데스크톱 | WS · 127.0.0.1 | `devices/desktop/scripts/setup-glassist.ps1:9` |
| 8766 | Windows Skydive MCP | 데스크톱 | HTTP · Tailscale 어댑터 IP | `devices/desktop/scripts/setup-skydive.ps1:25` |
| 8766 | PhoneBox (host 네트워크) | ds218plus (NAS) | TCP · 0.0.0.0 (host) | `devices/ds218plus/projects/phonebox/compose.yaml:6` |
| 8770 | PhoneBox 관리자·설정 (저장) | ds218plus (NAS) | HTTP · 127.0.0.1 | `devices/ds218plus/projects/phonebox/compose.yaml:6` |
| 8770 | PhoneBox NAS 터널 (`ssh -L 8770:127.0.0.1:8770`) | 데스크톱 | TCP · 127.0.0.1 → NAS 8770 | `devices/desktop/scripts/run-phonebox-nas-tunnel.ps1:19` |
| 8777 | silent-hub 모니터·웹 TUI | 데스크톱 | HTTP · 0.0.0.0 (방화벽 LocalSubnet) | `tools/silent-hub/core.py:207` |
| 8788 | safe_pull_receiver | 공용 (tools) | HTTP · 127.0.0.1 (기본) | `tools/silent-hub/safe_pull_receiver.py:34` |
| 8790 | pickle@remote-bridge (remote-mcp) | 데스크톱 | HTTP · 0.0.0.0 (추적 config.json; 예시 기본 127.0.0.1) | `tools/silent-hub/remote-mcp/config.json:3` |
| 8899 | Vector (grafana 프로젝트) | ds218plus (NAS) | TCP · 0.0.0.0 | `devices/ds218plus/projects/grafana/compose.yaml:9` |
| 8899 | wallpad-ezville (EW11 TCP 수신) | ds218plus (NAS) | TCP · 0.0.0.0 | `devices/ds218plus/projects/wallpad-ezville/compose.yaml:8` |
| 8907 | MMPM MM 상태·모듈 중계 (Socket.IO) | pi4-display | TCP · 0.0.0.0 | `devices/pi4-display/docker/magic_mirror/docker-compose.yml:47` |
| 9000 | Portainer 웹 UI | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/portainer/compose.yaml:8` |
| 9000 | Portainer 웹 UI | pi5 | HTTP · 0.0.0.0 | `devices/pi5/docker/portainer/docker-compose.yml:13` |
| 9001 | Portainer Agent | pi4-display | TCP · 0.0.0.0 | `devices/pi4-display/scripts/setup_docker.sh:138` |
| 9120 | Hermes Mobile gateway Webapp | 데스크톱 | HTTP · LAN IP (방화벽 LocalSubnet) | `devices/desktop/scripts/setup-hermes-mobile.ps1:34` |
| 9223 | headless Chrome CDP (check-capture) | 데스크톱 | HTTP · 127.0.0.1 | `tools/silent-hub/web/check-capture.mjs:19` |
| 10200 | Wyoming Piper (한국어 TTS) | ds218plus (NAS) | TCP · 0.0.0.0 | `devices/ds218plus/projects/home-assistant/compose.yaml:44` |
| 10300 | Wyoming Whisper (한국어 STT) | ds218plus (NAS) | TCP · 0.0.0.0 | `devices/ds218plus/projects/home-assistant/compose.yaml:29` |
| 10300 | faster-whisper | pi4-display | TCP · 0.0.0.0 | `devices/pi4-display/docker/faster-whisper/docker-compose.yml:17` |
| 10300 | wyoming-moonshine-ko (컨테이너 내부) | 공용 (tools) | TCP · 0.0.0.0 | `tools/wyoming-moonshine-ko/wyoming_moonshine_ko.py:126` |
| 10302 | wyoming-moonshine-ko 호스트 공개 | 공용 (tools) | TCP · 10302 → 컨테이너 10300 | `tools/wyoming-moonshine-ko/compose.yaml:7` |
| 11434 | Ollama | 데스크톱 | HTTP · 0.0.0.0 | `devices/desktop/docker/ollama/compose.yaml:8` |
| 14674 | agent-bridge middleware (OpenAI 호환 API) | 데스크톱 | HTTP · 127.0.0.1 | `devices/desktop/scripts/setup-hermes-agent-bridge.ps1:53` |
| 14675 | headless-duckapi | 데스크톱 | HTTP · 127.0.0.1 | `tools/headless-duckapi/run.ps1:3` |
| 14676 | windows-mcp (streamable HTTP) | 데스크톱 | HTTP · 127.0.0.1 | `devices/desktop/scripts/setup-windows-mcp.ps1:37` |
| 18789 | OpenClaw Gateway | 데스크톱 | WS · 127.0.0.1 (loopback) | `devices/desktop/scripts/setup-openclaw-gateway.ps1:160` |
| 18789 | OpenClaw Gateway | ds218plus (NAS) | WS · 0.0.0.0 (host) | `devices/ds218plus/README.md:57` |
| 18789 | OpenClaw Gateway | pi5 | WS · 0.0.0.0 | `devices/pi5/docker/openclaw/docker-compose.yml:18` |
| 18789 | OpenClaw Gateway | b150m-am2 (ubuntu-server VM) | WS · LAN | `devices/b150m-am2/README.md:129` |
| 20128 | OmniRoute (OpenAI 호환 LLM 라우터) | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/omniroute/compose.yaml:23` |
| 30053 | Plane Finder 피더 | pi4-2gb | TCP · 0.0.0.0 | `devices/pi4-2gb/docker/flight_feeder/docker-compose.yml:80` |
| 30080 | Vaultwarden | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/vaultwarden/compose.yaml:8` |
| 30081 | ntfy | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/ntfy/compose.yaml:23` |
| 30082 | Forgejo 웹 | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/forgejo/compose.yaml:11` |
| 33000 | Grafana | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/grafana/compose.yaml:32` |
| 33001 | Metabase (이전 예정) | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/metabase/compose.yaml:8` |
| 33002 | WUD (What's Up Docker) | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/wud/compose.yaml:29` |
| 33003 | Homepage 상태판 | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/homepage/compose.yaml:20` |
| 35000 | Frigate 웹 UI | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/frigate/compose.yaml:8` |
| 38080 | Open WebUI | 데스크톱 | HTTP · 0.0.0.0 | `devices/desktop/docker/open-webui/compose.yaml:8` |
| 38080 | Dozzle | pi4-display | HTTP · 0.0.0.0 | `devices/pi4-display/docker/dozzle/docker-compose.yml:13` |
| 38081 | code-server (멈춤) | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/code-server/compose.yaml:14` |
| 38082 | Dozzle | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/dozzle/compose.yaml:9` |
| 38083 | SearXNG (HA 전용) | ds218plus (NAS) | HTTP · 127.0.0.1 | `devices/ds218plus/projects/home-assistant/compose.yaml:136` |
| 38084 | Shlink 본체 | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/shlink/compose.yaml:47` |
| 38085 | Shlink 관리 화면 | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/shlink/compose.yaml:77` |
| 39000 | authentik (SSO) | ds218plus (NAS) | HTTP · 0.0.0.0 | `devices/ds218plus/projects/authentik/compose.yaml:38` |
| 47990 | Sunshine 관리 콘솔 | 데스크톱 | HTTPS · 방화벽 LocalSubnet+tailnet | `devices/desktop/scripts/setup-sunshine.ps1:149` |
| 51820 | wg-easy WireGuard (미사용·멈춤) | ds218plus (NAS) | UDP · 0.0.0.0 | `devices/ds218plus/projects/wg-easy/compose.yaml:15` |
| 51820 | wireguard (미사용·멈춤) | ds218plus (NAS) | UDP · 0.0.0.0 | `devices/ds218plus/projects/wireguard/compose.yaml:26` |
| 51820 | wg-easy WireGuard | silent-oracle-1 | UDP · 0.0.0.0 | `devices/silent-oracle-1/projects/wg-easy/compose.yaml:22` |
| 51821 | wg-easy 관리 화면 (미사용·멈춤) | ds218plus (NAS) | TCP · 0.0.0.0 | `devices/ds218plus/projects/wg-easy/compose.yaml:16` |
| 51821 | wg-easy 관리 화면 | silent-oracle-1 | TCP · `<Tailscale IP>:51821` | `devices/silent-oracle-1/projects/wg-easy/compose.yaml:24` |

> `tools/quick-tunnel`은 고정 포트가 없다. 실행할 때마다 `127.0.0.1:0`(OS가 고른 임의 포트)에 로컬 서버를 열고 Cloudflare Quick Tunnel 주소로만 노출한다 (`tools/quick-tunnel/quick_tunnel.py:149`). `--port N`으로 기존 로컬 서비스를 가리킬 수 있다.

## 충돌·불일치

### 1. 데스크톱 TCP 8766 — 3개 서비스가 같은 번호 (실제 충돌)

| 서비스 | 용도 | 근거 |
| --- | --- | --- |
| PhoneBox LAN 서버 | 폰 Wi-Fi 접속용 LAN 서버. 방화벽 `PhoneBox LAN`(TCP 8766, LocalSubnet)과 8765–8766 포트 예약을 건다 | `devices/desktop/phonebox/config.json:121`, `devices/desktop/scripts/setup-phonebox-server.ps1:221` |
| GLaSSIST 애니메이션 WebSocket | `ws://127.0.0.1:8766`, silent-hub `glassist_state.py`가 구독 | `devices/desktop/scripts/setup-glassist.ps1:9`, `tools/silent-hub/glassist_state.py:15` |
| Windows Skydive MCP | Tailscale 어댑터에 바인딩하는 컴퓨터 제어 MCP 서버 | `devices/desktop/scripts/setup-skydive.ps1:25` |

- PhoneBox는 `netsh interface ipv4 add excludedportrange protocol=tcp startport=8765 numberofports=2`로 8765–8766을 예약한다 (`devices/desktop/scripts/setup-phonebox-server.ps1:226`). PhoneBox LAN과 GLaSSIST는 같은 주소(루프백/전체 인터페이스)에서 겹칠 수 있고, Skydive는 Tailscale IP에 같은 번호를 쓴다. 셋 중 하나만 기본값으로 켜 두거나 번호를 나눠야 한다.

### 2. NAS(218plus) TCP 3001 — FreeLLMAPI와 Uptime Kuma (설정 충돌)

- FreeLLMAPI: `devices/ds218plus/projects/home-assistant/compose.yaml:107` (`3001:3001`)
- Uptime Kuma: `devices/ds218plus/projects/uptime-kuma/compose.yaml:9` (`3001:3001`), `devices/ds218plus/projects/homepage/app/config/services.yaml:96` (`포트 3001 · uptime-kuma`)
- 같은 compose 주석은 "uptime-kuma는 33004로 옮김"이라고 하지만 (`devices/ds218plus/projects/home-assistant/compose.yaml:101`) 저장소에는 33004를 쓰는 compose 파일이 없다. README 표도 uptime-kuma를 3001로 적는다 (`devices/ds218plus/README.md:63`).

### 3. NAS TCP 8899 — grafana(Vector)와 wallpad-ezville (설정 충돌)

- Vector: `devices/ds218plus/projects/grafana/compose.yaml:9` (`8899:8899/tcp`)
- wallpad-ezville: `devices/ds218plus/projects/wallpad-ezville/compose.yaml:8` (`8899:8899/tcp`), EW11이 NAS 8899로 붙는다 (`devices/ds218plus/projects/wallpad-ezville/PACKETS.md:123`)

### 4. NAS UDP 51820 — wg-easy와 wireguard (미사용·멈춤 상태의 설정 충돌)

- 두 프로젝트가 모두 `51820:51820/udp`를 공개한다: `devices/ds218plus/projects/wg-easy/compose.yaml:15`, `devices/ds218plus/projects/wireguard/compose.yaml:26`. README 기준 둘 다 미사용·멈춤이다 (`devices/ds218plus/README.md:65`). 둘을 같이 켜면 충돌한다.

### 5. agent-bridge 기본 포트 표기 불일치 (14674 vs 8787 vs 0)

- 실제 데스크톱 기본 포트는 `14674`다: `devices/desktop/scripts/setup-hermes-agent-bridge.ps1:53`, `tools/silent-hub/tray-config.json:52`, `tools/silent-hub/agent-bridge/README.md:149`.
- 그러나 `tools/silent-hub/agent-bridge/slack/bridge.mjs:445`의 기본 `relayUrl`과 `tools/silent-hub/remote-mcp/config.example.json:22`의 `relay-health` curls는 `127.0.0.1:8787`을 가리킨다 (옛 번호로 보임). `tools/silent-hub/agent-bridge/config.example.json:3`은 `"port": 0`(OS 임의 배정)이라 README의 "desktop 기본 14674"와 다르다.

### 6. remote-mcp 바인딩 불일치 (8790)

- 추적 중인 `tools/silent-hub/remote-mcp/config.json:2`은 `"host": "0.0.0.0"`이고, 예시 설정 `config.example.json:2`과 `tools/silent-hub/remote-mcp/README.md:9`의 기본값은 `127.0.0.1`이다. `0.0.0.0`으로 둘 때는 문서대로 Windows 방화벽 인바운드를 프록시 장비 주소만 허용해야 한다.

### 7. 포트는 아니지만 함께 확인할 문서 표기

- `devices/ds218plus/projects/homepage/app/config/services.yaml`은 옮겨 간 Open WebUI(38080)·멈춘 code-server(38081)·Uptime Kuma(3001)를 그대로 나열한다. 실제 compose 위치와 상태는 각 행의 `Source file`을 따른다.
- `tools/silent-hub/agent-bridge/config.example.json:30`과 `:208`은 각각 freebuff(7799), headless-duckapi(14675/v1)를 기본 `bridge_url`로 둔다.

## 수신 포트가 아닌 참조 (클라이언트가 밖으로 붙는 대상)

- `127.0.0.1:5000` — Piper HTTP 엔드포인트 (`PIPER_URL` 기본값) — `tools/headless-duckapi/server/api.js:488`
- `127.0.0.1:4455` — OBS WebSocket (PhoneBox, 기능 꺼짐) — `devices/desktop/phonebox/config.json:893`
- `127.0.0.1:8085` — LibreHardwareMonitor — `devices/desktop/phonebox/config.json:29`
- `127.0.0.1:32500` — Plex 플레이어 — `devices/desktop/phonebox/config.json:26`
- `192.168.0.2:1883` — NAS MQTT 브로커 (theengs-gateway) — `devices/pi4-display/docker/theengs-gateway/docker-compose.yml:12`
- `homeassistant.local:8123` — Home Assistant — `tools/silent-hub/monitor-server.py:238`
- `host.docker.internal:11434` — desktop Open WebUI → Ollama 컨테이너 — `devices/desktop/docker/open-webui/compose.yaml:16`
- `watchtower:8080` — desktop FreeLLMAPI Docker 내부 주소 — `devices/desktop/docker/freellmapi/docker-compose.yml:11`
- `127.0.0.1:8787` — agent-bridge 옛 기본값으로 남은 참조 (위 5번) — `tools/silent-hub/remote-mcp/config.example.json:22`
