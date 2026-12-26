> 이 파일의 규칙은 [desktop 규칙](../desktop/AGENTS.md)과 [공통 규칙](../../AGENTS.md)에 더해 적용됨 (둘 다 함께 읽고 따를 것)

## samsung-550xda 전용

- 대상: Samsung 550XDA (Intel Celeron 6305, 15.6인치급), Windows 10 Pro Education
- 전체 셋업은 generic-windows lite 프로필 + Tailscale로 구성하고, OpenCode는 lite 프로필 포함분을 쓴다. 장비 전용 스크립트는 만들지 않고 공통 스크립트를 `devices/samsung-550xda/setup.ps1`에서 호출할 것
- SSH는 Windows 내장 OpenSSH를 쓴다. Win32-OpenSSH zip 설치본은 이 장비에서 배너 전 연결이 끊겨 제거했으므로 다시 설치하지 말 것
- README와 공개 문서에 hostname, 계정명, IP 같은 장비 식별 정보를 넣지 말 것
- `irm | iex`로 받아 실행되는 진입점 `setup.ps1`은 BOM 없이 ASCII만 사용할 것 (주석도 영어)
