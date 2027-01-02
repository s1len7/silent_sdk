# Synology DS218+

- 제조사: [시놀로지(Synology)](https://www.synology.com/)
- 모델명: DiskStation DS218+
  - [데이터시트](https://global.download.synology.com/download/Document/Hardware/DataSheet/DiskStation/18-year/DS218+/enu/Synology_DS218_Plus_Data_Sheet_enu.pdf)
- 지원OS: DSM 7.4

| 항목 | 사양 |
| --- | --- |
| CPU | Intel Celeron J3355 (2코어, 2.0GHz / 최대 2.5GHz), AES-NI |
| RAM | 12GB DDR3L (기본 2GB에서 업그레이드, 공식 지원 최대 6GB) |
| 저장장치 | 3.5"/2.5" SATA HDD·SSD 2베이 |
| 하드웨어 트랜스코딩 | H.264, H.265, MPEG-2, VC-1 (최대 4K) |
| 포트 | USB 3.0 x3, eSATA x1 |
| LAN | 기가비트(RJ-45) x1 |


## 기능

- 재설치 자동화 대신 Container Manager(Docker) 프로젝트의 생성·수정·업데이트를 관리함 (전체 Setup 없음)
- 프로젝트는 `projects/<프로젝트>/`에 두고, NAS의 `/volume1/docker/<프로젝트>`에 배포함
- 제어: 저장소를 받은 PC에서 ssh(키 인증)로 NAS에 접속해 실행
- 프로젝트 제어: [scripts/synoproj.py](scripts/synoproj.py) (Container Manager가 쓰는 DSM API로 생성·수정·빌드·시작·중지, DSM 화면과 상태가 같게 유지됨)

```bash
ssh silent-nas.local 'python3 - list' < devices/ds218plus/scripts/synoproj.py
```


### 프로젝트 목록

- 프로젝트: Container Manager의 프로젝트 하나 (compose 파일 하나), 서비스: 그 안의 컨테이너 하나

| 프로젝트 | 서비스 | 용도 | NAS 포트 | compose |
| --- | --- | --- | --- | --- |
| adguardhome | adguardhome | DNS 광고 차단 | 53, 3000 | [projects/adguardhome](projects/adguardhome/compose.yaml) |
| authentik | postgresql, server, worker | SSO(통합 로그인), 내부망 전용 | 39000 | [projects/authentik](projects/authentik/compose.yaml) |
| code-server | code-server | 웹 VS Code (멈춤) | 38081 | [projects/code-server](projects/code-server/compose.yaml) |
| dozzle | dozzle | 컨테이너 로그 보기 | 38082 | [projects/dozzle](projects/dozzle/compose.yaml) |
| grafana | vector, loki, grafana | 로그 수집·대시보드 | 1514/udp, 8899, 3100, 33000 | [projects/grafana](projects/grafana/compose.yaml) |
| home-assistant | homeassistant | 스마트홈 | 8123 (host) | [projects/home-assistant](projects/home-assistant/compose.yaml) |
| | whisper | 음성 인식 (HA 음성 비서) | 10300 | |
| | piper | 한국어 음성 합성 (HA 음성 비서) | 10200 | |
| | music-assistant | 음악 스트리밍 | 8095 (host) | |
| | eclipse-mosquitto | MQTT 브로커 | 1883 | |
| | esphome | ESP 기기 펌웨어 관리 | 6052 (host) | |
| | freellmapi | HA Assist용 LLM 프록시 (무료 프로바이더 통합) | 3001 | |
| | searxng | HA Assist 검색 도구 (네이버·구글·덕덕고, localhost 전용) | 38083 | |
| homepage | homepage | 서비스 상태판 (내부망 전용) | 33003 | [projects/homepage](projects/homepage/compose.yaml) |
| metabase | metabase | 데이터 시각화 (b150m-am2 ubuntu-docker VM으로 이전 예정, [이전 방법](../b150m-am2/vm/ubuntu-docker/README.md#nas에서-옮기기)) | 33001 | [projects/metabase](projects/metabase/compose.yaml) |
| nginx-proxy-manager | nginx-proxy-manager | 리버스 프록시 | 8080, 8181, 4443 | [projects/nginx-proxy-manager](projects/nginx-proxy-manager/compose.yaml) |
| node-red | node-red | 플로우 자동화 (HA 자동 업데이트 웹훅) | 1880 | [projects/node-red](projects/node-red/compose.yaml) |
| ntfy | ntfy | 알림 (WUD 새 버전 알림 → 주제 `nas-updates`) | 30081 | [projects/ntfy](projects/ntfy/compose.yaml) |
| ollama | ollama | `desktop`으로 이전됨 (2026-12-27, 실 데이터 이전 대기) | 11434 | [../desktop/docker/ollama](../desktop/docker/ollama/compose.yaml) |
| omniroute | omniroute | OpenAI 호환 LLM 라우터 (OpenUltron 두뇌, Vaaya 주력·FreeLLMAPI 예비) | 20128 | [projects/omniroute](projects/omniroute/compose.yaml) |
| open-webui | open-webui | `desktop`으로 이전됨 (2026-12-27, 실 데이터 이전 대기) | 38080 | [../desktop/docker/open-webui](../desktop/docker/open-webui/compose.yaml) |
| openclaw | openclaw | OpenClaw Gateway (주 Gateway, 텔레그램·기본 모델 freellmapi/auto) | 18789 | [projects/openclaw](projects/openclaw/compose.yaml) |
| phonebox | phonebox, phonebox-proxy | PhoneBox 패널 서버 (NAS 수치 표시, 설정 페이지는 비밀번호 없이 내부망에만 열림) | 8766 (host), 8770 (터널), 8765 (프록시 보기 전용) | [projects/phonebox](projects/phonebox/compose.yaml) |
| frigate | frigate | 녹화 전용 CCTV (객체 탐지 끔, 7일 보관) | 35000 | [projects/frigate](projects/frigate/compose.yaml) |
| portainer | portainer | 컨테이너 관리 UI | 8000, 9000 | [projects/portainer](projects/portainer/compose.yaml) |
| shlink | shlink, shlink-db, shlink-web | 단축 URL 자동 생성 (관리 화면 내부망 전용) | 38084, 38085 | [projects/shlink](projects/shlink/compose.yaml) |
| tailscale | tailscale | VPN (tailnet 이름 `silent-nas-ts`) | - (host) | [projects/tailscale](projects/tailscale/compose.yaml) |
| uptime-kuma | uptime-kuma | 서비스 감시 | 3001 | [projects/uptime-kuma](projects/uptime-kuma/compose.yaml) |
| vaultwarden | vaultwarden | 비밀번호 관리 (authentik SSO 연결) | 30080 | [projects/vaultwarden](projects/vaultwarden/compose.yaml) |
| wg-easy | wg-easy | WireGuard VPN (미사용, 멈춤, 이 NAS 커널에서 동작 안 함) | 51820/udp, 51821 | [projects/wg-easy](projects/wg-easy/compose.yaml) |
| wireguard | wireguard | WireGuard VPN (미사용, 멈춤, 이 NAS 커널에서 동작 안 함) | 51820/udp | [projects/wireguard](projects/wireguard/compose.yaml) |
| wud | wud | 이미지 새 버전 확인 | 33002 | [projects/wud](projects/wud/compose.yaml) |
| forgejo | forgejo | 자체 Git 호스팅 (로컬망) | 30082, 2223 | [projects/forgejo](projects/forgejo/compose.yaml) |

- Home Assistant와 함께 쓰는 서비스(음성 인식·합성, 음악, MQTT, ESPHome)는 home-assistant 프로젝트 하나에 서비스로 둠 (데이터는 `home-assistant/<서비스>/` 아래)


### FreeLLM API

- NAS에서 운영함. desktop 설치 기능은 삭제됨

- Setup: Docker Compose 설치 (home-assistant 프로젝트 서비스, 포트 3001)
  - Docker Desktop이 없으면 건너뜀 (setup-docker 먼저 실행)
  - 저장소를 clone/update하고 `.env`에 `ENCRYPTION_KEY`를 생성 (값은 출력하지 않음)
  - `docker compose up -d`로 컨테이너 실행 후 `http://localhost:3001/api/ping` 준비 대기
  - 재실행 시: 이미 실행 중이면 건너뜀
  - 설치 후 수동 작업: 첫 계정 생성, 프로바이더 키 추가, 통합 키 복사, `FREELLMAPI_API_KEY` 설정, `npx freellmapi setup-claude --url http://localhost:3001 --dry-run` 확인 후 적용

### OmniRoute

- NAS에서 운영함. desktop 설치 기능은 삭제됨 (2026-12-27 이전, 시험 설치·속도 비교 후 참조 전환)
- 프로젝트: [projects/omniroute/compose.yaml](projects/omniroute/compose.yaml) (포트 20128, 데이터는 `projects/omniroute/data/` 바인드 마운트, `.env`는 NAS 프로젝트 폴더에 두고 git에 올리지 않음)
  - 이미지 v3.8.57 digest 고정 (v3.8.56 이하 보안 취약점 수정, 갱신·키 교체 절차는 [projects/omniroute/README.md](projects/omniroute/README.md))
  - `REQUIRE_API_KEY` 유지 (내부망에 열리므로 무키 요청은 401)
  - 데이터 폴더 소유자와 컨테이너 사용자 불일치로 compose에 `user: "1026:100"` 지정
  - FreeLLMAPI 예비 연결이 NAS 호스트명을 쓰므로 compose에 `extra_hosts`로 호스트 지정
  - `STORAGE_ENCRYPTION_KEY`가 데이터와 묶여 있어 `.env`와 데이터를 쌍으로 백업할 것

### WUD (이미지 새 버전 확인)

- 프로젝트: [projects/wud/compose.yaml](projects/wud/compose.yaml) (What's Up Docker, 매일 05:00에 모든 컨테이너 이미지의 새 버전을 확인해 웹 화면에 표시)
- 웹 화면: `http://<NAS>:33002` (계정 `admin`, 비밀번호는 NAS의 `/volume1/docker/wud/.env`의 `WUD_AUTH_ADMIN_PASSWORD`)
- 설정: [projects/wud/.env.example](projects/wud/.env.example)


### 자동 업데이트

- AS-IS 기준, 테스트 중 (homepage 시범 1개로 며칠 지켜본 뒤 확대 여부 결정)
- 스크립트: [scripts/auto-update.py](scripts/auto-update.py) (DSM 작업 스케줄러 `container auto update`, 매일 05:10, NAS 배포 위치 `/volume1/docker/auto-update/`)
- WUD를 쓰지 않고 스크립트가 직접 이미지를 받아 보고, 바뀐 허용 목록 프로젝트만 DSM API로 다시 만듦. 지금 허용 목록은 homepage 시범 1개
- 업데이트 뒤 헬스체크에 실패하면 옛 이미지로 되돌리고 ntfy `nas-updates`로 알림 (ntfy 주소와 토큰은 WUD `.env`에서 읽음)


### ntfy (알림)

- 프로젝트: [projects/ntfy/compose.yaml](projects/ntfy/compose.yaml) (로그인한 사용자만 쓸 수 있음, iOS 즉시 알림은 ntfy.sh 중계 사용)
- 웹 화면: `http://<NAS>:30081` (계정 `admin`, 비밀번호는 NAS의 `/volume1/docker/ntfy/.env`의 `NTFY_ADMIN_PASSWORD`)
- WUD가 새 버전을 찾으면 하루 한 번 묶어서 주제 `nas-updates`로 보냄 (WUD `.env`의 `WUD_NTFY_URL`, `WUD_NTFY_TOKEN`)
- 폰: ntfy 앱에서 서버 주소와 `nas-updates` 구독 (지금은 집 안 네트워크에서만 접속됨)


### Homepage (서비스 상태판)

- 프로젝트: [projects/homepage/compose.yaml](projects/homepage/compose.yaml) (내부망 전용, nginx-proxy-manager로 공개하지 않음)
- 웹 화면: `http://<NAS>:33003` (로그인 없음)
- 서비스마다 이름·포트·프로젝트와 상태 점 2개: 첫째 컨테이너 상태 (초록 실행 중 · 주황 멈춤 · 빨강 확인 불가), 둘째 웹 응답 (실행 중이어야 하는 웹 서비스만)
- 서비스 목록: [projects/homepage/app/config/services.yaml](projects/homepage/app/config/services.yaml) (NAS 주소는 `.env`의 `HOMEPAGE_VAR_NAS`)


### authentik (SSO)

- 프로젝트: [projects/authentik/compose.yaml](projects/authentik/compose.yaml) (내부망 전용, `http://<NAS>:39000`)
- 관리자: `akadmin` (비밀번호를 모르면 NAS에서 복구 링크를 만들어 로그인: `docker exec authentik-server-1 ak create_recovery_key 1440 akadmin`, 1440은 분)
- 연결한 서비스 (authentik 애플리케이션 slug, 집 안에서만 SSO 동작, 각 서비스의 기존 비밀번호 로그인은 그대로 됨)

| 서비스 | slug | 서비스 쪽 설정 |
| --- | --- | --- |
| vaultwarden | `vaultwarden` | compose의 `SSO_*`, 값은 vaultwarden `.env` ([.env.example](projects/vaultwarden/.env.example)) |
| grafana | `grafana` | compose의 `GF_AUTH_GENERIC_OAUTH_*`, 값은 grafana `.env` ([.env.example](projects/grafana/.env.example)), authentik Admins 그룹은 Grafana 관리자 |
| portainer | `portainer` | Portainer 관리자 화면 > Settings > Authentication > OAuth (Custom)에서 입력 |

- 클라이언트 ID·비밀값은 authentik 관리자 화면 > 애플리케이션 > 공급자에서 확인

### OpenClaw (Gateway)

- 프로젝트: [projects/openclaw/compose.yaml](projects/openclaw/compose.yaml) (NAS에서 실행되는 주 Gateway, 포트 18789, 메모리 상한 1.5GiB, `restart: unless-stopped`, host 네트워크: LAN 직접 접속과 Tailscale Serve 접속을 구분하기 위함)
- 기본 모델: `freellmapi/auto` (home-assistant 프로젝트의 FreeLLMAPI 경유, 통합 키는 NAS `/volume1/docker/openclaw/.env`의 `FREELLMAPI_API_KEY`, 형식은 [projects/openclaw/.env.example](projects/openclaw/.env.example))
- 채널: 텔레그램 폴링 (NAS에서만 실행, 다른 장비에서 같은 봇을 켜면 충돌)
- desktop Companion: 집 내부망 `ws://silent-nas.local:18789`로 연결 (desktop 쪽 설정은 [../desktop/docs/setup-agents.md](../desktop/docs/setup-agents.md)의 OpenClaw Companion 섹션)
- 아이폰 앱: Tailscale Serve 주소 `wss://silent-nas-ts.tail77a702.ts.net`로 연결 (아이폰에서 Tailscale을 켜야 닿음)
- 설정·스킬·workspace: NAS `/volume1/docker/openclaw/home/node/.openclaw/` (compose가 컨테이너 `/home/node/.openclaw`에 연결), Gateway 토큰은 NAS `.env`의 `OPENCLAW_GATEWAY_TOKEN` (git에 올리지 않음)

### silent-inbox (비밀 톡방·셋업 로그 수신)

- 프로젝트: [projects/silent-inbox](projects/silent-inbox/README.md) (NAS `/volume1/homes/silent/silent-inbox/server.py`, localhost 6874 전용, `run.sh` 감시 루프가 죽으면 다시 띄움)
- 부팅 자동 실행: DSM 작업 스케줄러 부팅 작업 `silent-inbox`
- 외부 공개: DSM 역방향 프록시 `silent-inbox`가 `inbox.<synology-ddns>.synology.me:6873` HTTPS를 localhost 6874로 넘김 (443은 Home Assistant가 사용 중)
- 설계: [docs/architecture/setup-log-reporting.md](../../docs/architecture/setup-log-reporting.md)
- 다시 실행 시: 이미 떠 있으면 `run.sh`가 바로 종료하고, 로그 수신은 격리 폴더에 저장 후 접수 응답을 돌려줌
- 복호화: NAS `/volume1/homes/silent/silent-inbox/decrypt-log.py <파일.enc> <출력 폴더>` (저장소 원본 [tools/decrypt-log/decrypt-log.py](../../tools/decrypt-log/decrypt-log.py)). HMAC 태그 검증 후 해제하며, 해제 총량 25MB와 파일 100개 상한, `..`와 절대경로 차단을 적용함
- 보관: 격리 3일, 읽은 로그 30일, 전체 500MB 상한. 상한을 삭제 후에도 넘으면 새 수신을 507로 거부하고 텔레그램으로 1시간에 한 번만 알림

## Container Manager 운영 규칙·API 매뉴얼

### DSM API (`SYNO.Docker.Project`)

- 도우미 스크립트: [scripts/synoproj.py](scripts/synoproj.py) (예: `ssh silent-nas.local 'python3 - list' < scripts/synoproj.py`)
- 호출: `sudo /usr/syno/bin/synowebapi --exec api=SYNO.Docker.Project method=<동작> version=1 <인자>=<JSON 값>`
  - 인자 값은 JSON으로 넣음 (문자열도 따옴표 포함, 예: `id='"<프로젝트 ID>"'`)
  - 결과는 출력 마지막의 JSON(`success`, `error.code`, `data`)으로 판단 (`*_stream` 동작은 진행 로그 뒤에 JSON이 옴)
- 조회: `list`(인자 없음, `data`가 ID별 프로젝트), `get`(`id`, compose 내용 `content`와 상태 `status`)
- 생성: `/volume1/docker/<프로젝트>` 폴더를 먼저 만들고 `create`(`name`, `share_path`=`/docker/<프로젝트>`, `content`=compose 내용, `enable_service_portal`=false, `service_portal_name`="", `service_portal_port`=0, `service_portal_protocol`="")
- 수정: `update`(`id`, `content`) — 폴더의 `compose.yaml`도 함께 바뀜
- 빌드(컨테이너 다시 만들기·시작): 반드시 `build_stream`(`id`)을 쓸 것
  - `build`는 컨테이너를 실행하지만 Container Manager의 컨테이너 프로필을 만들지 않아 이후 `start`·`stop`·`restart`가 실패함 (`container ... profile should exist`, 오류 코드 1202)
  - 기존 프로젝트에 서비스를 새로 넣으면 첫 `build_stream`이 컨테이너는 띄우고 1202로 끝날 수 있음. 이때 `build_stream`을 한 번 더 실행하면 프로필이 만들어짐
  - `build_stream`은 이미지를 새로 받지 않음 (`docker compose up`과 같음). 이미지 업데이트는 `docker pull` 후 `build_stream`
- 시작·중지·재시작: `start`, `stop`, `restart`(`id`)
- 삭제: `delete`(`id`) — 프로젝트·컨테이너와 **그 프로젝트가 쓰던 이미지까지** 지우고, 폴더와 `compose.yaml`은 남김
- 오류 확인: NAS `/var/log/messages`에서 `synowebapi_SYNO.Docker.Project`로 검색

### Compose 작성·볼륨·포트 규칙

- 이미지는 공식 이미지를 우선 사용하고, 없으면 가장 많이 쓰이는 이미지(예: `linuxserver/*`)를 사용
- 프로젝트 하나당 `projects/<프로젝트>/` 폴더 하나에 `compose.yaml`과 값이 빈 `.env.example`을 함께 둠
- 볼륨의 NAS 쪽 경로는 프로젝트 폴더 기준 상대 경로로, 컨테이너 경로에서 맨 앞 `/`만 뺀 것과 같게 함
  - 예: `./config:/config`, `./app/data:/app/data`, `./etc/letsencrypt:/etc/letsencrypt`
  - 서비스가 여러 개인 프로젝트는 앞에 서비스 이름 폴더를 붙임 (예: `./postgresql/var/lib/postgresql/data:/var/lib/postgresql/data`), 공용 폴더는 붙이지 않음 (예: authentik의 `./data`)
  - 파일 하나를 넣을 때도 같은 규칙 (예: `./vector/etc/vector/vector.yaml:/etc/vector/vector.yaml:ro`)
  - NAS 자체 자원은 절대 경로 유지 (`/var/run/docker.sock`, `/etc/localtime`, `/dev/...`, `/lib/modules`, `/volume1/music` 등)
- 포트 규칙
  - 기본 포트를 쓸 수 있으면 기본 포트를 그대로 사용
  - 기본 포트가 겹치면 먼저 쓰던 서비스가 유지 (`3000`은 사용자 지정으로 `adguardhome`, `grafana`는 `33000:3000`), 나중 서비스는 NAS 쪽 포트를 `3` + 기본 포트로 둠 (예: `33000:3000`, `38080:8080`, `30080:80`)
  - 그 포트도 쓰이고 있으면 1씩 올림 (예: `ntfy` `30081:80`, `Homepage` `33003:3000`)
  - 예외: DSM 포트(`22`, `80`, `443`, `5000`, `5001`) 금지, `host` 네트워크 서비스는 기본 포트 유지, 공유기 포트포워딩·외부 기기가 가리키는 포트(`nginx-proxy-manager` `8080`·`8181`·`4443`, `vector` `1514/udp`·`8899`)는 변경 금지

### 이미지 업데이트 (WUD) · Home Assistant 점검

- 이미지 새 버전 확인은 [projects/wud](projects/wud/compose.yaml)로 함
- 자동 업데이트는 허용 목록 프로젝트만 [scripts/auto-update.py](scripts/auto-update.py)가 수행 (DSM 작업 스케줄러 `container auto update`, 매일 05:10, NAS 배포 위치 `/volume1/docker/auto-update/`). 허용 목록 밖과 멈춘 프로젝트는 건드리지 않음
- 메이저 버전 업그레이드(예: postgres 16 → 18)와 버전 고정 태그(`authentik`, `forgejo` 등)는 허용 목록에 넣지 않음
- Home Assistant 설정 검사 명령: `docker exec home-assistant python3 -m homeassistant --script check_config -c /config` (`.storage/` 수정 시 `SYNO.Docker.Container` `stop`·`start`, 인자 `name`)
- Homepage 상태판 반영: [projects/homepage/app/config/services.yaml](projects/homepage/app/config/services.yaml)을 NAS에 복사한 뒤 `homepage` 프로젝트를 `restart`
