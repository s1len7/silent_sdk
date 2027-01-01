> 이 파일의 규칙은 [공통 규칙](../../AGENTS.md)에 더해 적용됨 (공통 규칙도 함께 읽고 따를 것)

## imac-27-2019 전용

- 대상: Apple iMac (Retina 5K, 27-inch, 2019), macOS Sequoia 15. 공통 스크립트 규칙은 [device-and-setup.md](../../docs/agent/rules/device-and-setup.md)를 따른다.
- 이 장비는 **`sudo` 권한을 받을 수 없다**: 모든 모듈은 `sudo` 없이 사용자 권한으로 실행하고, 관리자 권한이 필요한 작업은 하지 말고 사용자에게 안내한다.
- 모듈은 `devices/imac-27-2019/scripts/setup_<기능>.sh`에 두고, `devices/imac-27-2019/setup.sh`의 `modules` 목록과 `README.md`에 함께 추가한다.
- 스크립트는 macOS 기본 **bash 3.2**에서도 동작하게 쓴다 (연관 배열·`mapfile`·`${var,,}` 등 bash 4 이상 문법 금지).
- 공통 함수는 `scripts/lib.sh`를 쓰고, 이미 설정돼 있으면 `skip_done "<메시지>"`로 종료 코드 3을 반환한다.
- 셸 프로필(`~/.zshrc` 등)은 사용자 확인 없이 수정하지 말고, 필요한 줄만 안내한다.
- 전역 지침서 규칙은 `scripts/lib_agent_rules.sh`에 두고, 각 에이전트 설치 스크립트 끝에서 자기 규칙만 적용한다.
  - 현재 대상 7종: Claude Code · OpenCode · Kilo · Codex · Gemini CLI · Cline CLI · Antigravity CLI. (Freebuff·Hermes는 전역 지침서 경로 공식 확인 전 제외)
- 애드온 등록 대상 정본 표는 [README.md § 애드온 등록 대상 정본](README.md#애드온-등록-대상-정본)을 따르고, 대상을 바꿀 때는 표를 먼저 고친다. (감지는 실행 파일 존재 기준: `scripts/lib.sh`의 `agent_exe_path`)
