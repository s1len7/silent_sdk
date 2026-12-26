# Samsung 550XDA

- 제조사: Samsung
- 모델명: 550XDA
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
irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/samsung-550xda/setup.ps1 | iex
```

- 전체 셋업 구성: generic-windows lite 프로필 + Tailscale + Node.js + Kilo. OpenCode는 lite 프로필에 포함됨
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
