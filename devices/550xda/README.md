# Samsung 550XDA

- 제조사: Samsung
- 모델명: 550XDA
- 별칭: 삼성노트북, Samsung 550XDA
- 지원OS: Windows 10 Pro Education (64-bit)

| 항목 | 사양 |
| --- | --- |
| CPU | Intel Celeron 6305 (2코어 2스레드, 1.80GHz) |
| RAM | 8GB |
| 저장장치 | NVMe SSD 128GB + SATA SSD 256GB (물리 디스크 2개) |
| 디스플레이 | 15.6인치급 |
| 그래픽 | Intel UHD Graphics (CPU 내장) |
| 무선 | Intel Wi-Fi 6 AX201 |

## 기능

- 전체 Setup: PowerShell에서 이 한 줄만 실행 ([setup.ps1](setup.ps1)):

```powershell
irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/550xda/setup.ps1 | iex
```

- 전체 셋업 구성: generic-windows lite 프로필 + Tailscale + Node.js + Kilo + Wake-on-LAN + 최적화 + 자동로그인 + Reason Network + TailRemote. OpenCode는 lite 프로필에 포함됨
- 다시 실행 시: 이미 설정된 단계는 건너뛰고, 실패했거나 안 된 단계만 다시 진행함
- SSH: Windows 내장 OpenSSH 사용 (zip 설치본은 이 장비에서 접속이 끊겨 교체함)
- 공통 스크립트(`generic-windows/scripts/`)의 자세한 설명은 [generic-windows README](../generic-windows/README.md) 참고

### tailscale

- Setup: [generic-windows/scripts/setup-tailscale.ps1](../generic-windows/scripts/setup-tailscale.ps1) (공통 모듈, 로그인은 사용자가 직접)
  - 다시 실행 시: 서비스 실행 중, PATH 등록, 연결 상태가 모두 정상이면 건너뜀

### opencode

- Setup: [generic-windows/scripts/setup-opencode.ps1](../generic-windows/scripts/setup-opencode.ps1) (generic-windows lite 프로필에 포함)
  - 다시 실행 시: 이미 설치돼 있으면 건너뜀

### kilo-cli

- Setup: [generic-windows/scripts/setup-kilo-cli.ps1](../generic-windows/scripts/setup-kilo-cli.ps1) (공통 모듈, 앞 단계 [setup-nodejs.ps1](../generic-windows/scripts/setup-nodejs.ps1)로 Node.js 먼저 설치. lite 프로필에는 없고 이 장비만 호출. 로그인 없이 익명 무료 모델 사용, 텔레메트리 끔)
  - 다시 실행 시: 이미 설치돼 있고 텔레메트리가 꺼져 있으면 건너뜀

### wake-on-lan

- Setup: [generic-windows/scripts/setup-wake-on-lan.ps1](../generic-windows/scripts/setup-wake-on-lan.ps1) (공통 모듈, lite 프로필에는 없고 이 장비만 호출. 유선·무선 깨우기 설정과 빠른 시작 끄기)
  - 다시 실행 시: 설정이 모두 켜져 있으면 건너뜀
  - BIOS에 WOL 항목 없음 (2026-12-27 확인). 무선 절전 깨우기는 설정 적용 후에도 시험 실패, 유선 종료 상태 깨우기는 케이블 연결 후 시험 필요

### optimization

- Setup: [generic-windows/scripts/setup-optimization.ps1](../generic-windows/scripts/setup-optimization.ps1) (공통 모듈, lite 프로필에는 없고 이 장비만 호출. 절전 끄기(공통 setup-power 모듈 재사용), 잠금화면 위젯·광고·제안 끄기, 시각 효과 최고 성능과 고성능 전원 계획 적용)
  - 다시 실행 시: 설정이 모두 적용돼 있으면 건너뜀

### autologon

- Setup: [generic-windows/scripts/setup-autologon.ps1](../generic-windows/scripts/setup-autologon.ps1) (공통 모듈, lite 프로필에는 없고 이 장비만 호출. 재부팅 후 자동로그인, Microsoft 계정으로 검증됨 2026-12-27. 비밀번호는 사용자가 Autologon 창에서 직접 입력)
  - 다시 실행 시: 자동로그인이 이미 켜져 있으면 건너뜀

### reason-network

- Setup: [generic-windows/scripts/setup-reason-network.ps1](../generic-windows/scripts/setup-reason-network.ps1) (공통 모듈, lite 프로필에는 없고 이 장비만 호출. 이 장비의 Kilo가 Reason Network 팀에 합류)
  - 다시 실행 시: 이미 가입돼 있고 MCP가 등록돼 있으면 건너뜀

### tailremote

- Setup: [generic-windows/scripts/setup-tailremote.ps1](../generic-windows/scripts/setup-tailremote.ps1) (공통 모듈, lite 프로필에는 없고 desktop과 이 장비가 직접 호출. TailRemote 원격 데스크톱 호스트를 설치해 폰·다른 PC 브라우저로 이 장비 화면을 봄. Tailscale 주소(7443)와 내부망 주소(7444) 모두 사용, 방화벽은 내부망과 tailnet 범위로 좁히고, 잠금 화면·UAC에서도 키 입력이 되도록 Remote Unlock 보조 서비스를 켬. 관리자 권한 필요)
  - 다시 실행 시: 설치돼 있고 호스트가 Ready이고 Direct Network가 켜져 있고 방화벽 규칙이 좁혀져 있고 자동 시작이 등록돼 있고 Remote Unlock 서비스가 실행 중이면 건너뜀
