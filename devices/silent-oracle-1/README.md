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

## 기능

- 전체 Setup 없음 (설치 모듈 미작성)
- 제어: desktop에서 ssh(키 인증)로 접속
  - 개인 키: desktop `~/.ssh/oracle-vm.key`
  - 사용자: `ubuntu`

```powershell
ssh -i "$env:USERPROFILE\.ssh\oracle-vm.key" ubuntu@<공인 IP>
```

### Caddy

- 오픈소스 웹 서버: [공식 홈페이지](https://caddyserver.com/), [GitHub](https://github.com/caddyserver/caddy)

- Setup: 없음 (2026-12-22 수동 설치, 모듈 미작성)
- 다시 실행 시: 해당 없음
- 리버스 프록시로 DDNS 주소 `https://silent-oracle-1.mooo.com/` 접속을 Uptime Kuma `127.0.0.1:3001`로 넘김. Uptime Kuma는 내부에만 묶어 두고 밖에 열리는 것은 Caddy의 80·443뿐
  - compose 파일: 인스턴스 `~/caddy/compose.yaml`, 설정 `~/caddy/Caddyfile`
  - HTTPS 인증서는 Caddy가 자동 발급·갱신
  - Oracle 보안 목록과 VM 방화벽에서 80·443 개방

### Uptime Kuma

- Setup: 없음 (2026-12-22 수동 설치, 모듈 미작성)
- 다시 실행 시: 해당 없음
- Docker 컨테이너로 실행 중 (재시작 정책 `unless-stopped`, Docker 부팅 자동 시작)
  - compose 파일: 인스턴스 `~/uptime-kuma/compose.yaml`, 데이터 `~/uptime-kuma/data/`
  - 보안상 `127.0.0.1:3001`에만 묶음. 공인 IP로 열려 있지 않음
  - 접속: DDNS 주소 `https://silent-oracle-1.mooo.com/` (FreeDNS, 위 Caddy가 HTTPS로 공개, 2026-12-22 응답 확인)
  - Tailscale에도 `silent-oracle-1`로 가입돼 있음. Serve는 Caddy와 443이 겹쳐 끔
  - 또는 desktop에서 SSH 터널을 열고 브라우저에서 `http://127.0.0.1:3001`

```powershell
ssh -i "$env:USERPROFILE\.ssh\oracle-vm.key" -L 3001:127.0.0.1:3001 ubuntu@<공인 IP>
```

- 목적: 외부에서 집 서비스를 감시하고, 메모리 사용률(설치 직후 약 42%)로 유휴 회수를 막음
  - 초기 관리자 계정과 감시 대상 등록은 아직 안 함

### 작업 예정

- 필수: DDNS 자동 갱신 설정. 갱신 스크립트 `~/update-ddns.sh`와 10분 주기 실행은 걸려 있으나, FreeDNS 사이트 502 장애(2026-12-22)로 갱신 URL을 아직 못 가져옴
  - freedns.afraid.org 로그인 → Dynamic DNS에서 `silent-oracle-1.mooo.com`의 Direct URL을 복사해 VM `~/.freedns-update-url`에 넣고 `chmod 600` 후 `~/update-ddns.sh` 실행
  - 공인 IP가 바뀌어도 주소가 따라가게 하는 작업이라 미루지 말 것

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
