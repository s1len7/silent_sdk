# ASUS B85M-G

- 제조사: ASUS
- 모델명: B85M-G 메인보드 장비
- 지원OS: Windows 10 Home 64-bit (빌드 19045)

| 항목 | 사양 |
| --- | --- |
| CPU | Intel Core i3-4150 (2코어 4스레드, 3.50GHz) |
| 메인보드 | ASUS B85M-G, BIOS 0904 (2014-01-06) |
| RAM | 16GB |
| 저장장치 | Samsung SSD 840 EVO 120GB |
| 그래픽 | NVIDIA GeForce 9500 GT 512MB |
| 무선 | Realtek RTL8188CU USB 802.11n |
| 유선 | Realtek PCIe GBE (2026-12-30 확인 시 케이블 미연결) |

## 기능

- 전체 Setup: 이 장비 전용 [setup.ps1](setup.ps1)이 generic-windows standard 프로필과 tailremote를 내부 호출합니다. PowerShell에서 이 한 줄만 실행합니다.

```powershell
irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/asus-b85m-g/setup.ps1 | iex
```

- 2026-12-30 셋업 결과: 전체 19단계 중 OK 7, SKIP 11, FAIL 1(RaiDrive). 이후 .NET Desktop Runtime 10을 설치하고 RaiDrive를 다시 실행해 설치를 마쳤습니다.
- 다시 실행 시: 이미 설정된 단계는 건너뛰고, 실패했거나 안 된 단계만 다시 진행합니다.
- Windows 10 Home이라 원격 데스크톱 호스트(RDP)는 지원되지 않습니다.
- 공통 스크립트(`generic-windows/scripts/`)의 자세한 설명은 [generic-windows README](../generic-windows/README.md)를 참고합니다.

### tailremote

- Setup: [generic-windows/scripts/setup-tailremote.ps1](../generic-windows/scripts/setup-tailremote.ps1) (공통 모듈, standard 프로필에는 없고 이 장비만 호출. TailRemote 원격 데스크톱 호스트를 설치해 폰·다른 PC 브라우저로 이 장비 화면을 봄. Tailscale 주소(7443)와 내부망 주소(7444) 모두 사용, 방화벽은 내부망과 tailnet 범위로 좁히고, 잠금 화면·UAC에서도 키 입력이 되도록 Remote Unlock 보조 서비스를 켬. 관리자 권한 필요)
- 다시 실행 시: 설치돼 있고 호스트가 Ready이고 Direct Network가 켜져 있고 방화벽 규칙이 좁혀져 있고 자동 시작이 등록돼 있고 Remote Unlock 서비스가 실행 중이면 건너뜀
