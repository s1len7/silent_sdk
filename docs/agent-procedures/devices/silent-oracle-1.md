# silent-oracle-1 전용 상세 절차 (how)

> 이 문서는 [devices/silent-oracle-1/AGENTS.md](../../../devices/silent-oracle-1/AGENTS.md)의 how 원문이다. 본문에는 what만 남기고, 해당 업무를 할 때만 이 문서를 연다. 충돌하면 AGENTS.md를 따른다.

---

> 이 파일의 규칙은 [공통 규칙](../../AGENTS.md)에 더해 적용됨 (공통 규칙도 함께 읽고 따를 것)

## silent-oracle-1 전용

- 대상: Oracle Cloud Always Free 인스턴스 silent-oracle-1 (VM.Standard.E2.1.Micro, 1 OCPU·RAM 1GB, Ubuntu 24.04 LTS), 테넌시 silentium, 홈 리전 서울(ap-seoul-1)
- 무료 한도를 넘기는 리소스는 만들지 말 것
  - AMD 마이크로 1GB 두 대, ARM A1 합쳐서 2 OCPU·12GB, 블록 볼륨 총 200GB까지가 Always Free
  - Shape를 고를 때 Always Free-eligible 표시를 확인할 것
- 제어는 desktop에서 ssh(키 인증)로 접속해 실행할 것
  - 개인 키: desktop `~/.ssh/oracle-vm.key`, 사용자 `ubuntu`
  - 비밀번호를 묻는 대화형 입력 없이 실행되게 할 것 (ssh `BatchMode=yes`)
  - 공인 IP는 Ephemeral이라 중지 후 시작하면 바뀔 수 있음. 주소는 콘솔에서 확인할 것
- 저사양(1GB)이므로 상주 프로그램과 무거운 설치는 피할 것
- 7일 유휴 시 회수될 수 있으므로, 상시 도는 서비스를 둘 때는 사용률이 회수 기준을 넘는지 확인할 것
- 포트 개방은 보안 목록(메뉴 → 네트워킹 → 가상 클라우드 네트워크 → 보안 목록)과 인스턴스 방화벽(ufw/iptables) 양쪽을 함께 확인할 것
- 예외: 재설치 자동화가 목적이 아니므로 전체 설치 진입점(`setup`)을 두지 않음
