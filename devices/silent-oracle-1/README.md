# Oracle Cloud VM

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
