> 이 파일의 규칙은 [desktop 규칙](../desktop/AGENTS.md)과 [공통 규칙](../../AGENTS.md)에 더해 적용됨 (둘 다 함께 읽고 따를 것)

## thinkpad-s2-2g 전용

- 대상: Lenovo ThinkPad S2 2G(2nd Gen) (7세대 Intel Core 노트북, 13.3"), Windows 10 Pro
- thinkpad 전용 스크립트만 `devices/thinkpad-s2-2g/scripts/`에 두고, 공통 기능은 `devices/desktop/scripts/`와 `devices/generic-windows/scripts/`의 스크립트를 `devices/thinkpad-s2-2g/setup.ps1`에서 호출할 것
- `irm | iex`로 받아 실행되는 진입점 `setup.ps1`과 부트스트랩이 원격으로 읽는 모듈은 BOM 없이 ASCII만 사용할 것 (주석도 영어). 나머지 `.ps1` 주석은 루트 규칙대로 한글로 쓸 것
