# silent-oracle-1

- 제조사: [오라클(Oracle)](https://www.oracle.com/cloud/)
- 모델명: Oracle Cloud Infrastructure Always Free 인스턴스
  - [Always Free 리소스 문서](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
- 지원OS: Ubuntu 24.04 LTS
- 테넌시: silentium, 홈 리전 서울(ap-seoul-1), Free Tier 계정

| 항목 | 사양 |
| --- | --- |
| 인스턴스 이름 | silent-oracle-1 |
| Shape | VM.Standard.E2.1.Micro (AMD, Always Free) |
| CPU | 1 OCPU (실효 1/8 OCPU) |
| RAM | 1GB |
| 저장장치 | 부트 볼륨 46.6GB (Always Free 총 200GB 한도 안) |
| 네트워크 | 공인 IPv4 (Ephemeral, 재시작 시 바뀔 수 있음), 아웃바운드 월 10TB |

## 접속

- desktop에서 ssh(키 인증)로 접속, 사용자 `ubuntu`
  - SSH 키 파일 사용 시 (개인 키: desktop `~/.ssh/oracle-vm.key`)

```powershell
ssh -i "$env:USERPROFILE\.ssh\oracle-vm.key" ubuntu@<공인 IP>
```

  - bw(Vaultwarden) 사용 시 (키를 임시 파일로 꺼내 접속하고 지움)

```powershell
. $HOME\silent_sdk\tools\bw-session\bw-session.ps1; $s=Read-BwSession; $k="$env:TEMP\oracle-vm.key"; (bw get item 'oracle-vm.key' --session $s --raw | ConvertFrom-Json).sshKey.privateKey | Set-Content $k -Encoding ascii; ssh -i $k ubuntu@<공인 IP>; Remove-Item $k
```

## 기능

- 전체 Setup 스크립트: [setup.sh](setup.sh) (Tailscale 설치, A1 생성 재시도만 실행. 나머지는 ssh에서 개별 스크립트 실행, 설치 모듈 일부 미작성)

### DDNS 자동 갱신

- [FreeDNS](https://freedns.afraid.org/) 서브도메인 [silent-oracle-1.mooo.com](https://silent-oracle-1.mooo.com/)이 공인 IP 변경을 따라가게 함. 이 주소가 Caddy HTTPS 접속 주소임 (2026-12-22 응답 302 확인)
- Setup: [scripts/setup-ddns.sh](scripts/setup-ddns.sh) (갱신 스크립트 `~/update-ddns.sh` 생성, 10분 주기 크론 등록)
- 다시 실행 시: 크론이 이미 있으면 건너뜀
- 토큰이 든 Direct URL은 VM `~/.freedns-update-url` 파일(권한 600)에만 둠. 저장소와 채팅에 넣지 않음
  - 가져오는 곳: [FreeDNS](https://freedns.afraid.org/) 로그인 → Dynamic DNS → `silent-oracle-1.mooo.com`의 Direct URL

### 저사용률 알림

- CPU와 메모리 사용률이 둘 다 20% 미만이면 하루 한 번 텔레그램으로 알림 (Oracle 유휴 회수 조건 감시, 2026-12-22 추가)
- Setup: [scripts/setup-low-usage-alert.sh](scripts/setup-low-usage-alert.sh) (VM `~/low-usage-alert.sh` 생성, 1시간 주기 크론 등록)
- 다시 실행 시: 크론이 이미 있으면 건너뜀
- 텔레그램 토큰과 채팅 ID는 VM `~/.telegram-notify` 파일(권한 600)에만 둠. 파일이 없으면 알림 없이 로그만 남김

### Caddy

- 오픈소스 웹 서버 ([공식 홈페이지](https://caddyserver.com/), [GitHub](https://github.com/caddyserver/caddy)). DDNS 주소의 HTTPS를 맡아 인증서를 자동 발급함
- Setup: 없음 (2026-12-22 수동 설치, 모듈 미작성)
- 다시 실행 시: 해당 없음
- compose: [projects/caddy/compose.yaml](projects/caddy/compose.yaml), 설정: [projects/caddy/Caddyfile](projects/caddy/Caddyfile) (비밀정보 없음, VM 실물과 같음)
  - VM 실물: `~/caddy/compose.yaml`, `~/caddy/Caddyfile`, 데이터 `~/caddy/data/`
  - 80·443만 열고, Docker 네트워크 `proxy`로 Uptime Kuma 컨테이너(`uptime-kuma:3001`)에 넘김
  - Oracle 보안 목록과 VM 방화벽에서 80·443 개방

### Uptime Kuma

- Setup: 없음 (2026-12-22 수동 설치, 모듈 미작성)
- 다시 실행 시: 해당 없음
- Docker 컨테이너로 실행 중 (재시작 정책 `unless-stopped`, Docker 부팅 자동 시작)
  - compose 파일: 인스턴스 `~/uptime-kuma/compose.yaml`, 데이터 `~/uptime-kuma/data/`
  - 포트를 열지 않고 Docker 네트워크 `proxy`로만 Caddy와 연결됨
  - Tailscale에도 `silent-oracle-1`로 가입돼 있음. Serve는 Caddy와 443이 겹쳐 끔

- 목적: 외부에서 집 서비스를 감시하고, 메모리 사용률(설치 직후 약 42%)로 유휴 회수를 막음
  - 관리자 계정 생성과 감시 대상 6개 등록 완료 (2026-12-22). 외부망 기준 감시
  - 텔레그램 알림 연결 완료 (2026-12-22). 감시 6개 전부에 연결, 시험 알림 전송 확인
    - 봇 토큰과 채팅 ID는 볼트에서 VM `~/.telegram-notify`(권한 600)로 옮긴 값을 씀. 저장소와 채팅에 넣지 않음
    - 설정 전 DB 백업: VM `~/uptime-kuma/data/kuma.db.bak-20261222-telegram`

### Tailscale

- [Tailscale](https://tailscale.com) 클라이언트 설치와 tailnet 로그인 ([GitHub](https://github.com/tailscale/tailscale), 라이선스 BSD-3-Clause)
- Setup: [scripts/setup-tailscale.sh](scripts/setup-tailscale.sh) (공식 apt 저장소 `pkgs.tailscale.com` 등록 후 `tailscale` 설치, `tailscaled` 서비스 실행, 로그인)
  - 다시 실행 시: `tailscale` 패키지가 설치돼 있고 `tailscaled`가 실행 중이고 로그인돼 있으면 건너뜀 (`SKIP_EXIT=3`)
- 로그인: `.env`의 `TS_AUTHKEY`가 있으면 그 키로 자동 로그인, 없으면 터미널에 뜬 URL을 브라우저에서 열어 로그인 ([.env.example](.env.example) 참고)
  - 키도 터미널도 없으면 로그인만 건너뜀 (SKIP). 나중에 `sudo tailscale up`으로 로그인
- 업데이트는 apt로 받음 (`sudo apt update && sudo apt upgrade`)
- 이 VM은 tailnet에 `silent-oracle-1`으로 가입돼 있음. 출구 노드 설정은 아래 [Tailscale 출구 노드](#tailscale-출구-노드) 참고

### Tailscale 출구 노드

- 폰·노트북 트래픽을 이 VM을 거쳐 나가게 하는 출구 노드 제공 (2026-12-22 광고 켬, 관리 콘솔 승인 완료, 2026-12-22 desktop 측정 켬 약 42Mbps·끔 약 121Mbps)
- Setup: [scripts/setup-exit-node.sh](scripts/setup-exit-node.sh) (IP 포워딩 sysctl 등록, `tailscale set --advertise-exit-node`)
- 다시 실행 시: 같은 설정을 다시 적용함
- 사용 여부는 쓰는 장비의 Tailscale 앱에서 장비별로 켜고 끔. VM 쪽 제공을 끄면 전체 차단
- 승인은 [Tailscale 관리 콘솔](https://login.tailscale.com/admin/machines)에서 `silent-oracle-1`의 exit node 허용을 켜야 함

### wg-easy

- [wg-easy](https://github.com/wg-easy) WireGuard VPN 서버 (2026-12-22 시험 설치)
- Setup: [scripts/setup-wg-easy.sh](scripts/setup-wg-easy.sh) (VM `~/wg-easy/compose.yaml` 생성, 컨테이너 기동)
- 다시 실행 시: compose를 다시 만들어 기동함
- compose 원본: [projects/wg-easy/compose.yaml](projects/wg-easy/compose.yaml) (비밀번호와 Tailscale IP는 비운 값. 실물은 VM `~/wg-easy/compose.yaml`, 권한 600)
  - 관리자 아이디는 `admin`, 비밀번호는 silent님이 직접 정해 바꿈 (2026-12-22). 설치 때 만든 임시 비밀번호 파일은 삭제함
  - 관리 화면은 Tailscale IP의 51821 포트에만 묶음. 인터넷에 열려 있지 않음
  - WireGuard UDP 51820은 Oracle 보안 목록에서 개방함 (2026-12-22)
  - 관리 화면이 HTTP라 `INSECURE=true`가 없으면 로그인 쿠키가 버려져 로그인 화면에 머무름 (2026-12-22 실측)
  - 이미지 태그는 `ghcr.io/wg-easy/wg-easy:15`를 씀. `latest`는 15보다 옛 버전이라 `INIT_*` 설정이 안 먹어 재시작을 반복함 (2026-12-22 실측). `stable`·`lts` 태그는 없음

### Beszel

- [Beszel](https://github.com/henrygd/beszel) 서버 모니터링 허브 (2026-12-22 설치). CPU·메모리·디스크·네트워크 그래프
- Setup: 없음 (수동 설치, 모듈 미작성)
- 다시 실행 시: 해당 없음
- compose: VM `~/beszel/compose.yaml`, 데이터 `~/beszel/data/`
  - 관리 화면은 Tailscale IP 8090 포트에만 묶음. 인터넷에 열려 있지 않음
  - 알림은 임계값 초과와 오프라인만 됨. 사용률 미만 알림은 아래 저사용률 알림이 맡음
  - 에이전트 `beszel-agent` 컨테이너 연결 완료 (2026-12-22). 허브와 에이전트 모두 host 네트워크, 에이전트는 Tailscale IP 45876 포트에만 묶음
  - 허브가 브리지 네트워크면 호스트 Tailscale IP의 에이전트에 닿지 못해 host 네트워크로 바꿈 (2026-12-22 실측)

### OpenCode

- [OpenCode](https://opencode.ai/) CLI 에이전트 v2.6.6 (2026-12-22 설치, 공식 설치 스크립트). 무료 모델은 계정 없이 사용
- Setup: 없음 (수동 설치, 모듈 미작성)
- 다시 실행 시: 해당 없음
- 상시 실행하지 않고 SSH 접속해 필요할 때 실행함. 메모리 여유가 작아 다른 무거운 작업과 동시 실행 주의
- 대화형 실행 확인 (2026-12-23, SSH 접속해 직접 실행). 기본 모델은 big-pickle
- 비대화형 실행(`opencode run`)도 동작함 (2026-12-23 실측). 인사말 한 문장에 65.7초 걸렸고 CPU 사용은 1초 남짓으로, 대부분 모델 목록·에이전트 정보 로딩(약 36초)과 응답 대기임. 제한 시간 60초로는 답이 오기 전에 잘리므로 최소 2분으로 잡을 것
- 비대화형 SSH에서는 `opencode`를 바로 못 찾음. PATH 등록이 대화형 셸(`~/.bashrc`)에만 있어 자동화할 때는 전체 경로 `~/.opencode/bin/opencode`를 쓸 것
- Kilo 7.10.0은 설치했다가 지움 (2026-12-22 설치, 2026-12-23 삭제). 버전 확인만으로 메모리 157MiB, 빈 화면 267MiB까지 늘고 CPU 1코어를 계속 써서 이 VM에서는 비추천. npm 전역 설치는 플랫폼 바이너리 4벌(각 327MB)을 동시에 풀어 메모리 1GB·스왑 없음 조건에서 VM을 멈추게 했음 (강제 재부팅으로 복구). 이 VM에 npm 전역 설치를 다시 시도하지 말 것

### fail2ban

- SSH 무차별 대입 차단 (2026-12-23 설치). 10분 안에 5회 실패하면 1시간 차단
- Setup: [scripts/setup-fail2ban.sh](scripts/setup-fail2ban.sh) (`/etc/fail2ban/jail.local` 생성, 서비스 활성화)
- 다시 실행 시: 설정이 같고 서비스가 돌고 있으면 SKIP
- Tailscale 대역(100.64.0.0/10)과 localhost는 차단 제외라 자기 접속은 잠기지 않음. 상주 메모리 약 36MB (2026-12-23 실측) <!-- secret-ok: intentional, tracked in improvement item 1.1 -->

### 스왑

- 스왑 파일 2GB (`/swapfile`, fstab 등록, 2026-12-22 추가). 메모리 1GB·스왑 없음 조건에서 부하가 몰리면 시스템 전체가 멈춰 강제 재부팅이 필요했음 (같은 날 2회)
- Setup: 없음 (수동 설정, 모듈 미작성)
- 다시 실행 시: 해당 없음

### Reason Network

- 상태: 설치·가입 완료 (2026-12-25, Reason 0.2.1225). `reason network who`에서 이 VM이 `silent-oracle-1` 멤버로 온라인 확인
- 목적: 상시 온라인 앵커. desktop이 꺼져 있어도 Muse의 Reason 발송 출구와 새 장비 가입 경로가 유지되게 함
- 방식: 서버를 여는 것이 아니라 이 VM을 기존 `silent` 네트워크 멤버로 가입시키는 것. 데몬이 상주함
- Setup: 없음 (설치 모듈 미작성, 2026-12-25 수동 설치). 진행 순서 기록
- 다시 실행 시: 해당 없음 (수동 설치, 설치 모듈 미작성)
  - 1. 공식 설치 스크립트([install.sh](https://reasonmachines.com/install.sh), [공식 문서](https://docs.reason.bot/docs/network))로 Reason CLI 설치 (`~/.local/bin/reason`, PATH는 `~/.bashrc`에 추가됨). 아무 디렉토리에서 실행 가능

```bash
curl -fsSL https://reasonmachines.com/install.sh | bash -s -- network
```

  - 2. desktop에서 발급한 기존 네트워크 초대 링크로 가입. 로그인 링크는 silent님이 직접 눌러 승인함
  - 3. `reason network who`로 이 VM이 온라인 멤버로 보이는지 확인 (완료)
  - 4. desktop을 끈 상태에서도 Muse 발송이 되는지 확인 (미확인)
- 초대 링크와 로그인 코드는 저장소와 채팅에 넣지 않음. 필요하면 desktop에서 `reason network invite`로 다시 발급함
- 데몬 상주 메모리 약 11MB (2026-12-25 실측, RSS). RAM 1GB에서 부담 없음

### A1 생성 재시도

- 목적: 서울 리전 ARM A1(2 OCPU·12GB, Always Free) 용량이 열리면 `silent-oracle-2`를 자동 생성함 (2026-12-28 결정, 종전 알림 전용 안을 대체)
- 방식: 이 VM의 cron이 5분마다 용량을 조회하고, 열리면 Ubuntu 24.04 ARM 이미지·기존 서브넷·공인 IP·기존 SSH 공개키로 생성한 뒤 텔레그램으로 알리고 멈춤. 용량 부족이면 조용히 다음 주기에 재시도하고, 그 밖의 생성 실패는 한 번 알림
- 인증: Instance Principal. OCI API 키 파일을 두지 않음
  - 전제: 콘솔에서 Dynamic Group(매칭 규칙은 이 인스턴스 ID만)과 정책 4개(`manage instance-family`, `use virtual-network-family`, `use volume-family`, `manage compute-capacity-reports`, 모두 `in tenancy`) 설정 필요. 없으면 API가 404 `NotAuthorizedOrNotFound`를 반환함 (2026-12-28 실측)
- Setup: [scripts/setup-a1-retry.sh](scripts/setup-a1-retry.sh) ([projects/a1-capacity-alert](projects/a1-capacity-alert/) 파일을 VM `~/a1-capacity-alert/`로 복사하고 5분 주기 크론 등록)
- 다시 실행 시: 파일 덮어쓰고 크론은 같은 줄이 있으면 건너뜀

## 참고

### 외부 접속 확인

- 2026-12-22 확인: freedns.afraid.org, duckdns.org, noip.com, dynu.com 모두 DNS 조회와 HTTPS 접속 성공
- DNS 서버를 올릴 경우 공인 DNS를 열어 두면 증폭 공격에 악용될 수 있으므로 허용 범위를 사설 경로로 좁힐 것

- 콘솔: [cloud.oracle.com](https://cloud.oracle.com)에서 테넌시 `silentium`으로 로그인
  - 인스턴스: 메뉴 → 컴퓨트 → 인스턴스
  - 무료 한도: 메뉴 → 거버넌스 및 관리 → 테넌시 관리 → 한도, 할당량 및 사용량
  - 포트 개방: 메뉴 → 네트워킹 → 가상 클라우드 네트워크 → 보안 목록

### 무료 한도와 주의

- AMD 마이크로는 1GB 두 대까지, ARM A1은 합쳐서 2 OCPU·12GB까지 Always Free
  - 2026-12-22 기준 서울 리전 A1은 용량 부족으로 생성 실패 (자리 나면 재시도)
- 7일 동안 CPU·네트워크·메모리 사용률이 모두 20% 미만이면 유휴 인스턴스로 회수될 수 있음
- Windows Server는 무료 한도에서 돌릴 수 없음 (ARM 이미지 없음, AMD 마이크로는 1GB, Windows 이미지는 라이선스 유료)
- 공인 IP는 Ephemeral이라 인스턴스를 중지했다 켜면 바뀔 수 있음. 고정하려면 Reserved IP로 전환할 것
