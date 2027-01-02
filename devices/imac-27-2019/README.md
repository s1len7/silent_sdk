# imac-27-2019

- 제조사: [Apple](https://www.apple.com/)
- 모델명: iMac (Retina 5K, 27-inch, 2019), 모델 식별자 iMac19,1
- 지원OS: macOS Sequoia 15
- 제약: 이 장비는 `sudo` 권한을 받을 수 없어 모든 Setup과 모듈은 관리자 권한 없이 사용자 계정으로 실행함
- 작성 원칙: [AGENTS.md](AGENTS.md) 참고 (공통 규칙은 [상위 AGENTS.md](../../AGENTS.md))

| 항목 | 사양 |
| --- | --- |
| CPU | Intel Core i5 6코어, 3.1GHz |
| RAM | 32GB |
| GPU | AMD Radeon Pro 575X (VRAM 4GB) |
| 디스플레이 | 27형 Retina 5K (5120 x 2880) |
| 저장장치 | SSD 512GB |
| 무선 | Wi-Fi 802.11ac |


## 단축키

macOS 기본 단축키 (Windows 키보드를 쓰면 `Command` = Windows 키, `Option` = Alt)

| 기능 | macOS | Windows에서는 |
| --- | --- | --- |
| 화면 잠금 | `Control` + `Command` + `Q` | `Win` + `L` |
| 로그아웃 (확인 창) | `Shift` + `Command` + `Q` | |
| 로그아웃 (바로) | `Option` + `Shift` + `Command` + `Q` | |
| 검색 (Spotlight) | `Command` + `Space` | `Win` + `S` |
| 한/영 전환 | `Control` + `Space` (설정에 따라 `Caps Lock`) | `한/영` |
| 앱 전환 | `Command` + `Tab` | `Alt` + `Tab` |
| 같은 앱의 창 전환 (VSCode 등) | `Command` + `` ` `` | `Alt` + `` ` `` |
| VSCode 탭 전환 | `Control` + `Tab` | `Ctrl` + `Tab` |
| 앱 종료 | `Command` + `Q` | `Alt` + `F4` |
| 강제 종료 | `Option` + `Command` + `Esc` | `Ctrl` + `Shift` + `Esc` |
| 스크린샷 (전체 / 영역 / 도구) | `Shift` + `Command` + `3` / `4` / `5` | `Win` + `Shift` + `S` |


## 기능

- 전체 Setup: 터미널에서 이 한 줄만 실행 ([setup.sh](setup.sh)). 파일 없이 실행하면 저장소를 `~/silent_sdk`에 받은 뒤(이미 받았으면 `git pull`) 그 안의 `setup.sh`로 전체 설치:

```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/imac-27-2019/setup.sh | bash
```

- 다시 실행: 이미 받았으면 `bash ~/silent_sdk/devices/imac-27-2019/setup.sh` (이미 설정된 모듈은 건너뛰고, 실패·누락된 부분만 진행)
- 로그: `logs/imac-27-2019-<yyyyMMdd-HHmmss>/setup.log`
- 재부팅: 전체 Setup 끝에 재부팅. 모든 모듈이 OK면 묻지 않고 자동 재부팅, FAIL/SKIP이 하나라도 있으면 재부팅 여부를 물음(인터랙티브) 또는 안내만 출력(비대화형). sudo 없음 (`osascript`). 스크롤 방향·입력 소스 등은 재부팅/재로그인 후 적용됨
- 전역 에이전트 규칙: [scripts/lib_agent_rules.sh](scripts/lib_agent_rules.sh)에 규칙 본문과 대상 표가 있고, 각 에이전트 설치 스크립트가 끝날 때 자기 에이전트의 전역 지침서에 저장소 루트 `AGENTS.md` 참조 블록을 넣음. 대상은 Claude Code, OpenCode, Kilo, Codex, Gemini CLI, Cline CLI, Antigravity CLI 7개이며, OpenCode는 `opencode.json`의 `instructions`에도 규칙 경로를 넣음. 기존 지침서 내용은 지우지 않음
  - 다시 실행 시: 설치가 건너뛰어져도 규칙 블록이 오래됐으면 블록만 갱신하고, 이미 최신이면 건너뜀. 설치 자체가 실패하면 규칙을 적용하지 않음
  - Freebuff와 Hermes는 전역 지침서 파일 경로가 확인되지 않아 대상에서 뺌
- 이미 설치돼 있는 프로그램 (setup으로 설치하지 않음)
  - Git (`/usr/local/bin/git`)
  - Visual Studio Code (`/Applications/Visual Studio Code.app`, `code` 명령 사용 가능)

### scroll direction

- Setup: [scripts/setup_scroll_direction.sh](scripts/setup_scroll_direction.sh) (마우스·트랙패드의 "자연스러운 스크롤"을 꺼서 Windows와 같은 방향으로 스크롤, 로그아웃 후 다시 로그인해야 적용됨)
- 다시 실행 시: 자연스러운 스크롤이 이미 꺼져 있으면 건너뜀

### hangul input

- Setup: [scripts/setup_hangul_input.sh](scripts/setup_hangul_input.sh) (구름 입력기(`/Library/Input Methods/Gureum.app`)가 있으면 서드파티 입력 소스 저장소(`com.apple.inputsources`)에 구름 두벌식을 등록하고, 없으면 macOS 기본 한글 두벌식을 입력 소스에 추가. 입력 방법과 입력 모드 항목을 모두 넣고 입력 메뉴를 다시 시작해 바로 반영. 기존 입력 소스는 그대로 둠. 메뉴 막대에 나타나지 않으면 로그아웃 후 다시 로그인)
- 회사 로그인 스크립트(`kr.codyssey.gureum.init`)가 애플 한글을 끄고 구름을 선택하므로, 구름이 설치돼 있으면 구름을 등록함
- 다시 실행 시: 해당 입력기의 입력 방법과 입력 모드 항목이 모두 있으면 건너뜀. 빠진 항목만 추가

### input source shortcut

- Setup: [scripts/setup_input_source_shortcut.sh](scripts/setup_input_source_shortcut.sh) (한/영 전환 단축키를 macOS 기본값으로 되돌림: 이전 입력 소스 `Control` + `Space`, 입력 메뉴에서 다음 소스 `Control` + `Option` + `Space`. 시스템 설정에서 바뀐 값만 되돌리고 다른 단축키는 그대로 둠. 로그아웃 후 다시 로그인하거나 재부팅해야 적용됨)
- 다시 실행 시: 두 단축키가 이미 기본값이면 건너뜀

### finder home

- Setup: [scripts/setup_finder_home.sh](scripts/setup_finder_home.sh) (Finder의 새 윈도우 기본 위치를 홈 폴더(`~`)로 설정. 값을 바꾼 뒤 Finder를 다시 시작해 바로 적용하며, 열려 있던 Finder 창은 닫힘)
- 다시 실행 시: 새 윈도우 위치가 이미 홈 폴더면 건너뜀

### display brightness

- Setup: [scripts/setup_display_brightness_max.sh](scripts/setup_display_brightness_max.sh) (주 디스플레이인 내장 디스플레이의 밝기를 최대로 설정하고, 재부팅/로그인 후에도 유지되도록 사용자 LaunchAgent `com.silent.display-brightness-max`를 등록. 로그인 5초·15초 뒤 두 번 다시 설정. 관리자 권한 불필요, 외장 디스플레이는 대상 아님)
- 다시 실행 시: 주 디스플레이 밝기가 이미 최대면 건너뜀. 로그인 에이전트는 항상 최신 내용으로 갱신

### true tone

- Setup: [scripts/setup_true_tone_off.sh](scripts/setup_true_tone_off.sh) (주변광에 따른 색온도 자동 보정인 True Tone을 끔, 관리자 권한 불필요, 사용자별 설정)
- 다시 실행 시: True Tone이 이미 꺼져 있거나 이 디스플레이가 지원하지 않으면 건너뜀

### night shift

- Setup: [scripts/setup_night_shift_off.sh](scripts/setup_night_shift_off.sh) (시간대에 따른 화면 색온도 자동 변경인 Night Shift를 끔, 관리자 권한 불필요, 사용자별 설정)
- 다시 실행 시: Night Shift가 이미 꺼져 있으면 건너뜀

### vscode auto update off

- Setup: [scripts/setup_vscode_auto_update_off.sh](scripts/setup_vscode_auto_update_off.sh) (VS Code 자동 업데이트 확인과 업데이트 안내 팝업을 끔. 사용자 설정 `settings.json`의 `update.mode`를 `none`으로 바꾸고 다른 설정은 그대로 둠. 이미 실행 중이면 VS Code를 다시 시작한 뒤 적용됨)
- 다시 실행 시: `update.mode`가 이미 `none`이면 건너뜀. `settings.json`에 주석이 있어 읽을 수 없으면 덮어쓰지 않고 실패
<!--
### discord

- Setup: [scripts/setup_discord.sh](scripts/setup_discord.sh) (Discord DMG를 받아 `~/Applications`에 설치하고, 자동 업데이트 확인을 꺼서 관리자 권한 헬퍼 설치 팝업이 뜨지 않게 함. 설정은 `~/Library/Application Support/discord/settings.json`의 `SKIP_HOST_UPDATE=true`, 다른 키는 그대로 둠. 관리자 권한 불필요)
- 다시 실행 시: `Discord.app`이 설치돼 있고 `SKIP_HOST_UPDATE`가 이미 `true`면 건너뜀. 설치만 돼 있으면 설정만 적용
- 참고: 자동 업데이트를 끄므로 새 버전은 직접 받아 설치해야 함. `/Applications`에 설치된 앱을 업데이트하려면 관리자 권한이 필요하며, Discord가 실행 중이면 설정 적용을 위해 다시 시작해야 함
 -->
### dock apps

- Setup: [scripts/setup_dock_apps.sh](scripts/setup_dock_apps.sh) (Dock에 `Chrome`, `Terminal`, `VSCode`, `Discord` 바로가기를 이 순서로 추가하고, 기본으로 고정된 `Mail`, `TV`, `Music`, `Games`를 제거. 다른 Dock 항목은 그대로 둠. `Games`는 macOS Tahoe 26 이상에만 있음)
- 제거만: `bash scripts/setup_dock_apps.sh --remove` (`Mail`, `TV`, `Music`, `Games`만 제거, 다른 Dock 항목은 그대로 둠)
- 다시 실행 시: Dock 마지막 네 항목이 `Chrome`, `Terminal`, `VSCode`, `Discord` 순서이고 중복이 없으며 `Mail`, `TV`, `Music`, `Games`가 모두 없으면 건너뜀. 아니면 순서를 맞추고 네 앱을 제거. `--remove`는 네 앱이 모두 없으면 건너뜀

### nodejs

- Setup: [scripts/setup_nodejs.sh](scripts/setup_nodejs.sh) (Node.js 최신 LTS를 [nodejs.org](https://nodejs.org/) 공식 압축 파일로 관리자 권한 없이 `~/.local/node`에 설치하고, `node`·`npm`·`npx`를 `~/.local/bin`에 링크. OpenCode·Kilo와 `npx skills`에 필요)
- 다시 실행 시: `~/.local/node`에 Node.js 22.20 이상이 있고 링크가 모두 있으면 건너뜀. 설치만 돼 있으면 링크만 다시 만듦

### bitwarden cli

- Setup: [scripts/setup_bitwarden_cli.sh](scripts/setup_bitwarden_cli.sh) (공식 네이티브 실행 파일(macOS x64 zip)을 `~/.local/bin/bw`에 설치하고 Vaultwarden 서버에 연결. Node.js는 필요 없음. 전체 Setup에서 Node.js 다음에 실행)
- 다시 실행 시: 네이티브 `~/.local/bin/bw`가 있고 `~/.zshrc` PATH에 `~/.local/bin`이 있으며 `.env`의 `VAULTWARDEN_URL`과 서버 설정이 같으면 건너뜀. 옛 npm 설치가 남긴 링크는 네이티브 파일로 바꿈. `.env`가 없으면 예시에서 만들고 URL을 입력할 때까지 SKIP
- 설정: 첫 실행에서 만든 `.env`의 `VAULTWARDEN_URL`을 실제 HTTPS 주소로 바꿈. 예시 형식은 [.env.example](.env.example) 참고. `.env`는 Git에서 무시됨
- 금고 로그인/잠금 해제는 Tailscale 미연결 상태에서만 필요할 때 대화형으로 요청. 마스터 암호와 세션 키는 설정 파일이나 로그에 저장하지 않음
- 업데이트: `~/.local/bin/bw`를 지우고 이 단계를 다시 실행

### git

- Setup: [scripts/setup_git.sh](scripts/setup_git.sh) (전역 `user.name=silent`, `user.email`은 GitHub noreply 주소로 설정)
- 다시 실행 시: `user.name`·`user.email`이 모두 같으면 건너뜀. 다르거나 빠진 값만 설정

### shell path

- Setup: [scripts/setup_shell_path.sh](scripts/setup_shell_path.sh) (`~/.local/bin`을 `~/.zshrc`의 PATH에 추가해 `claude`·`node`·`opencode`를 새 터미널에서 바로 실행. 다른 내용은 그대로 둠)
- 다시 실행 시: `~/.zshrc`에 같은 PATH 줄이 있으면 건너뜀

### claude code

- Setup: [scripts/setup_claude_code.sh](scripts/setup_claude_code.sh) (공식 네이티브 설치 스크립트로 `~/.local/bin/claude`에 설치, 원본 [../../.claude/settings.template.json](../../.claude/settings.template.json)의 키와 저장소 경로(`permissions.additionalDirectories`)를 `~/.claude/settings.json`에 넣음, 다른 키는 그대로 둠. 위험 명령 차단 훅 `claude-guard.py`와 그 로그 모듈 `silent_log.py`를 `~/.claude/hooks/`에 복사해 등록함)
- 다시 실행 시: `claude` 명령이 있고 설정과 규칙 블록이 모두 같으면 건너뜀. 설치만 돼 있으면 설정만 적용하고, 규칙 블록이 오래됐으면 블록만 갱신
- 텔레메트리: 사용 지표와 오류 보고가 기본 켜짐. 원본 설정의 `env`에 `DISABLE_TELEMETRY=1`, `DISABLE_ERROR_REPORTING=1`을 넣어 끔 (사용자 `env` 값은 키 단위로 병합해 유지)
- 자동 모드: 원본 설정의 `env`에 `CLAUDE_CODE_AUTO_MODE_SERVER=0`을 넣어 서버 검사 대신 Claude Code 자체 분류기로 검사함. 텔레메트리를 끈 채 FreeLLMAPI 같은 비Claude 경로로 붙여도 자동 모드가 동작함 (2027-02-16부터 이 값은 무시됨)

### codex cli

- Setup: [scripts/setup_codex_cli.sh](scripts/setup_codex_cli.sh) ([Codex CLI](https://github.com/openai/codex)를 npm `@openai/codex` 최신으로 설치하고 `~/.local/bin/codex`로 링크)
- 다시 실행 시: `codex` 명령이 있고 규칙 블록이 최신이면 건너뜀. 규칙 블록이 오래됐으면 블록만 갱신
- 텔레메트리: 사용 분석이 기본 켜짐. `~/.codex/config.toml`의 `[analytics] enabled = false`로 끔
- 로그인·API 키는 설정하지 않음. 첫 실행에서 OpenAI 계정으로 로그인

### opencode

- Setup: [scripts/setup_opencode.sh](scripts/setup_opencode.sh) (공식 설치 스크립트로 OpenCode v2를 `~/.opencode/bin`에 설치하고 `~/.local/bin/opencode`로 링크, 무료 기본 모델 `opencode/deepseek-v4.1-flash-free`와 대체 모델 플러그인·목록을 `~/.config/opencode/`에 설정, 다른 키는 그대로 둠)
- 다시 실행 시: v2 실행 파일이 있고 기본 모델·대체 모델 설정과 규칙 블록이 모두 같으면 건너뜀. 설치만 돼 있으면 설정만 적용하고, 규칙 블록이 오래됐으면 블록만 갱신
- 텔레메트리: CLI에 제품 텔레메트리가 없어 끌 것이 없음. 세션 공유(`/share`)는 직접 실행할 때만 동작
- 무료 `opencode/*` 모델은 로그인이 필요 없음. 공용 장비이므로 API 키는 설정하지 않음

### kilo cli

- Setup: [scripts/setup_kilo_cli.sh](scripts/setup_kilo_cli.sh) ([Kilo Code CLI](https://kilo.ai/docs/code-with-ai/platforms/cli)를 npm `@kilocode/cli` 최신으로 설치하고 `~/.local/bin/kilo`로 링크)
- 다시 실행 시: `kilo` 명령이 있고 규칙 블록이 최신이면 건너뜀. 규칙 블록이 오래됐으면 블록만 갱신
- 텔레메트리: 제품 텔레메트리가 기본 켜짐. `~/.zshrc`의 `KILO_TELEMETRY_LEVEL=off`로 끔 (kilo.jsonc는 주석·대소문자 중복 키가 있을 수 있어 다시 쓰지 않음)
- 로그인·API 키는 설정하지 않음. 첫 실행에서 `/connect`로 계정 또는 모델 제공자를 연결

### gemini cli

- Setup: [scripts/setup_gemini_cli.sh](scripts/setup_gemini_cli.sh) ([Gemini CLI](https://github.com/google-gemini/gemini-cli)를 npm `@google/gemini-cli` 최신으로 설치하고 `~/.local/bin/gemini`로 링크)
- 다시 실행 시: `gemini` 명령이 있고 규칙 블록이 최신이면 건너뜀. 규칙 블록이 오래됐으면 블록만 갱신
- 텔레메트리: 익명 사용 통계가 기본 켜짐. `~/.gemini/settings.json`의 `privacy.usageStatisticsEnabled = false`로 끔
- 로그인·API 키는 설정하지 않음. 첫 실행에서 Google 계정으로 로그인하거나 API 키를 설정

### cline cli

- Setup: [scripts/setup_cline_cli.sh](scripts/setup_cline_cli.sh) ([Cline](https://cline.bot)을 npm `cline` 최신으로 설치하고 `~/.local/bin/cline`으로 링크)
- 다시 실행 시: `cline` 명령이 있고 규칙 블록이 최신이면 건너뜀. 규칙 블록이 오래됐으면 블록만 갱신
- 텔레메트리: 오류·사용 보고가 기본 켜짐. `~/.cline/data/settings/global-settings.json`의 `telemetryOptOut = true`로 끔 (적용하려면 Cline 재시작)
- 로그인·API 키는 설정하지 않음. 첫 실행에서 모델 제공자를 연결

### antigravity cli

- Setup: [scripts/setup_antigravity_cli.sh](scripts/setup_antigravity_cli.sh) ([Antigravity CLI](https://antigravity.google/docs/getting-started/) `agy` 최신을 공식 배포 매니페스트에서 받아 SHA-512를 확인하고 `~/.local/bin/agy`에 설치. 셸 프로필은 건드리지 않음)
- 다시 실행 시: `agy` 명령이 있고 규칙 블록이 최신이면 건너뜀. 규칙 블록이 오래됐으면 블록만 갱신
- 텔레메트리: 개인 계정은 Enable Telemetry가 기본 켜짐. `~/.gemini/antigravity-cli/settings.json`의 `enableTelemetry = false`로 로컬 설정을 끔. 계정 쪽 선택이 우선할 수 있어 `/config`에서도 확인
- 로그인·API 키는 설정하지 않음. 첫 실행에서 Google 계정으로 로그인
- 업데이트: 백그라운드에서 자체 업데이트 (`AGY_CLI_DISABLE_AUTO_UPDATE=true`로 끌 수 있음)

### freebuff cli

- Setup: [scripts/setup_freebuff_cli.sh](scripts/setup_freebuff_cli.sh) ([Freebuff](https://freebuff.com)를 npm `freebuff` 최신으로 설치하고 `~/.local/bin/freebuff`로 링크)
- 다시 실행 시: `freebuff` 명령이 있으면 건너뜀
- 텔레메트리: 프롬프트·사용 데이터·광고 신호를 수집하고 공식 opt-out 설정이 없어 끌 수 없음
- 로그인은 설정하지 않음. 첫 실행 전에 `freebuff login`으로 로그인하고, 프로젝트 폴더에서 `freebuff` 실행
- 모델 사용량까지 무료이고 텍스트 광고로 비용을 충당함. 프롬프트가 광고 분석에 쓰일 수 있음
- 업데이트: `npm i -g freebuff@latest`

### hermes agent

- Setup: [scripts/setup_hermes_agent.sh](scripts/setup_hermes_agent.sh) ([Hermes Agent](https://hermesagent.com)를 공식 설치 스크립트로 `~/.hermes`에 설치하고 `hermes` 명령을 `~/.local/bin`에 둠. 설정 마법사와 로그인 백그라운드 서비스는 건너뜀)
- 다시 실행 시: `hermes` 명령이 있으면 건너뜀
- 텔레메트리: 공유 지표는 opt-in이라 첫 실행 때 "Share with Nous"를 물음. `telemetry.shared_metrics.enabled/send = false`와 `offer_version = 2`를 미리 넣어 묻지 않고 수집·전송도 끔 (`offer_version`이 없으면 옛 답으로 보고 한 번 더 물음)
- 모델·계정은 설정하지 않음. 첫 실행 때 `hermes setup`으로 모델을 연결하고, 프로젝트 폴더에서 `hermes` 실행
- 업데이트: `hermes update`

### kiro cli

- Setup: [scripts/setup_kiro_cli.sh](scripts/setup_kiro_cli.sh) ([Kiro CLI](https://kiro.dev/docs/cli/setup.md)를 공식 설치 스크립트로 `~/.kiro`에 설치하고 `kiro-cli` 명령을 `~/.local/bin`에 둠)
- 다시 실행 시: `kiro-cli` 명령이 있고 규칙 블록이 최신이면 건너뜀. 규칙 블록이 오래됐으면 블록만 갱신
- 텔레메트리: 무료·개인 계정은 텔레메트리와 콘텐츠 공유가 기본 켜짐. `kiro-cli settings telemetry.enabled false`와 `kiro-cli settings codeWhisperer.shareCodeWhispererContentWithAWS false`로 끔
- 전역 지침서 규칙은 `~/.kiro/steering/AGENTS.md`에 적용 (항상 포함됨, [steering 문서](https://kiro.dev/docs/steering.md#agentsmd) 참고)
- 로그인은 설정하지 않음. 첫 실행에서 계정 연결
- 무료 티어: 월 50 크레딧

### superpowers

- Setup: [scripts/setup_superpowers.sh](scripts/setup_superpowers.sh) ([Superpowers](https://github.com/obra/superpowers) 스킬·플러그인을 설치된 에이전트에 맞는 방식으로 설치, `npx skills` 때문에 Node.js 22.20 이상 필요)
  - Claude Code: 공식 마켓플레이스에서 `superpowers` 플러그인을 프로젝트 범위로 설치
  - OpenCode: `superpowers`를 플러그인으로 설치
  - Kilo: 공식 플러그인이 없어 스킬만 `npx skills`로 저장소 `.agents/skills`(프로젝트 범위)에 설치
  - 다시 실행 시: 각 에이전트의 플러그인이 설정에 있고 스킬 폴더에 `SKILL.md`가 모두 있으면 건너뜀. 빠진 부분만 설치
- 텔레메트리: 스킬·플러그인 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행
  - 업데이트: Claude Code `claude plugin update superpowers@claude-plugins-official`, OpenCode `opencode plugin update`, `npx skills update -p`(저장소 루트에서)

### ponytail

- Setup: [scripts/setup_ponytail.sh](scripts/setup_ponytail.sh) ([Ponytail](https://github.com/DietrichGebert/ponytail) 스킬·플러그인을 설치된 에이전트에 맞는 방식으로 설치)
  - Claude Code: 공식 마켓플레이스에서 `ponytail` 플러그인을 사용자 범위로 설치
  - OpenCode·Kilo: `ponytail`을 플러그인으로 설치
  - 다시 실행 시: 각 에이전트의 플러그인이 설정에 있으면 건너뜀. 빠진 부분만 설치
- 텔레메트리: 스킬·플러그인 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행
  - 업데이트: Claude Code `claude plugin update ponytail@ponytail`, OpenCode `opencode plugin update`, Kilo `kilo plugin @dietrichgebert/ponytail --global --force`

### anthropic skills

- Setup: [scripts/setup_anthropic_skills.sh](scripts/setup_anthropic_skills.sh) ([Anthropic 스킬](https://github.com/anthropics/skills)을 설치된 에이전트에 맞는 방식으로 설치, `npx skills` 때문에 Node.js 22.20 이상 필요)
  - Claude Code: 공식 마켓플레이스에서 `document-skills`, `example-skills` 플러그인을 프로젝트 범위로 설치
  - OpenCode·Kilo: `npx skills`로 저장소 `.agents/skills`(프로젝트 범위)에 설치
  - 스킬 구성: `document-skills`의 xlsx·docx·pptx·pdf와 `example-skills`의 12개 스킬. 문서 스킬은 처음 사용할 때 필요한 Python·npm 패키지를 설치해야 할 수 있음
  - 다시 실행 시: Claude Code 플러그인이 설치돼 있고 스킬 폴더에 `SKILL.md`가 모두 있으면 건너뜀. 빠진 부분만 설치
- 텔레메트리: 스킬 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행
  - 업데이트: Claude Code `claude plugin update <플러그인 ID>`, `npx skills update -p`(저장소 루트에서)

### claude code setup

- Setup: [scripts/setup_claude_code_setup.sh](scripts/setup_claude_code_setup.sh) ([claude-code-setup](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-code-setup) 플러그인을 Claude Code에 설치. 공식 마켓플레이스 `claude-plugins-official` 사용)
- 다시 실행 시: 플러그인이 이미 설치돼 있으면 건너뜀
- 텔레메트리: 플러그인 자체는 텔레메트리가 없음
- 코드베이스를 분석해 훅·스킬·MCP 서버·서브에이전트·슬래시 명령 자동화를 추천하는 읽기 전용 스킬. Claude Code 전용
- 사용: Claude Code에서 프로젝트 자동화 추천을 요청

### fluent korean

- Setup: [scripts/setup_fluent_korean.sh](scripts/setup_fluent_korean.sh) ([fluent-korean](https://github.com/snflkd/fluent-korean) 한국어 지침을 설치된 전 에이전트의 전역 지침 파일에 마커 블록으로 적용. 본문 원본과 토글 도구는 [tools/fluent-korean](../../tools/fluent-korean/README.md))
- 다시 실행 시: 토글 상태가 기록돼 있으면 건너뜀. 꺼둔 에이전트를 다시 켜지 않음
- 텔레메트리: 지침 본문뿐이라 텔레메트리가 없음
- 조사·어미가 붙은 완전한 한국어 문장으로 답하게 하는 지침. Claude Code만이 아니라 설치된 전 에이전트 대상
- 사용: `tools/fluent-korean/toggle-fluent-korean.sh on|off|status`로 켜고 끄기. 새 세션부터 적용

### chrome devtools mcp

- Setup: [scripts/setup_chrome_devtools_mcp.sh](scripts/setup_chrome_devtools_mcp.sh) (설치된 AI 에이전트에 Chrome DevTools MCP `chrome-devtools`를 등록. 서버는 `npx -y chrome-devtools-mcp@latest --no-usage-statistics`로 실행되고, 처음 도구를 쓸 때 크롬을 직접 띄움)
  - Claude Code: 공식 플러그인 `chrome-devtools-mcp@chrome-devtools-plugins`로 설치 (MCP와 디버깅·성능 분석 스킬 7개가 함께 들어감)
  - OpenCode·Codex·Gemini CLI: 각 CLI의 `mcp add`로 사용자 범위에 등록
  - Kilo: `kilo mcp add`가 대화형 입력만 받아서 `~/.config/kilo/kilo.jsonc`의 `mcp` 키에 직접 추가
  - npx(Node.js)와 Google Chrome이 없으면 실패로 안내. 크롬은 자동 설치하지 않음
  - Claude Code 플러그인은 서버 인자를 지정할 수 없어 사용 통계 옵트아웃이 적용되지 않음. 업데이트는 `claude plugin update chrome-devtools-mcp@chrome-devtools-plugins`
  - 다시 실행 시: 각 에이전트의 `mcp list`(Claude Code는 `plugin list`)에 `chrome-devtools`가 있으면 건너뜀. 없는 에이전트만 등록
- 텔레메트리: 사용 통계와 CrUX URL 조회가 기본 켜짐. 등록 인자 `--no-usage-statistics --no-performance-crux`와 전역 설정 `~/.config/cd4a/config.json`의 `usageStatistics/performanceCrux = false`로 끔 (전역 설정은 Claude Code 플러그인 경로까지 적용)

### context7 mcp

- Setup: [scripts/setup_context7_mcp.sh](scripts/setup_context7_mcp.sh) (설치된 AI 에이전트에 Context7 MCP `context7`를 등록. 서버는 `npx -y @upstash/context7-mcp`로 실행되고, 최신 라이브러리 공식 문서를 가져와 에이전트가 옛 API를 지어내지 않게 함)
  - Claude Code·OpenCode·Codex·Gemini CLI: 각 CLI의 `mcp add`로 사용자 범위에 등록
  - Kilo: `kilo mcp add`가 대화형 입력만 받아서 `~/.config/kilo/kilo.jsonc`의 `mcp` 키에 직접 추가
  - 사용법: 에이전트에게 라이브러리 문서를 확인하라고 하면 Context7 도구로 최신 문서를 조회함. API 키 없이 동작하고, 키를 넣으면 사용량 한도가 늘어남
  - 다시 실행 시: 각 에이전트의 `mcp list`에 `context7`가 있으면 건너뜀. 없는 에이전트만 등록
- 텔레메트리: stdio 서버는 텔레메트리가 기본 꺼짐이라 끌 것이 없음
  - 업데이트: 서버가 `npx`로 실행되므로 별도 업데이트 없이 최신 패키지를 사용

### playwright mcp

- Setup: [scripts/setup_playwright_mcp.sh](scripts/setup_playwright_mcp.sh) (설치된 AI 에이전트에 Playwright MCP `playwright`를 등록. 서버는 `npx -y @playwright/mcp@latest`로 실행되고, 접근성 스냅샷 기반으로 브라우저를 조작함)
  - Claude Code·OpenCode·Codex·Gemini CLI: 각 CLI의 `mcp add`로 사용자 범위에 등록
  - Kilo: `kilo mcp add`가 대화형 입력만 받아서 `~/.config/kilo/kilo.jsonc`의 `mcp` 키에 직접 추가
  - 브라우저는 처음 도구를 쓸 때 Playwright가 자체 다운로드하므로 Google Chrome 설치는 필요 없음
  - 사용법: 에이전트에게 웹페이지 열기, 클릭, 입력 같은 브라우저 조작을 시키면 Playwright 도구로 실행함
  - 다시 실행 시: 각 에이전트의 `mcp list`에 `playwright`가 있으면 건너뜀. 없는 에이전트만 등록
- 텔레메트리: 패키지에 텔레메트리가 없어 끌 것이 없음
  - 업데이트: 서버가 `npx -y @playwright/mcp@latest`로 실행되므로 별도 업데이트 없이 최신 패키지를 사용

### rea mcp

- Setup: [scripts/setup_rea.sh](scripts/setup_rea.sh) ([REA](https://github.com/morluto/rea)를 npm `rea-agents` 최신으로 설치하고 `~/.local/bin/rea`로 링크한 뒤, `rea setup --yes --all-detected`로 감지된 에이전트 전체에 MCP 서버와 번들 스킬을 등록)
- 다시 실행 시: `rea` 명령이 있으면 설치는 건너뛰고 등록만 다시 맞춤 (기존 설정은 REA가 백업)
- 텔레메트리: 분석이 로컬에서 돌고 텔레메트리가 없어 끌 것이 없음
- 소스 코드 없는 앱(네이티브 바이너리, Electron, .NET, APK, 웹사이트)을 에이전트가 분석하게 하는 MCP 도구. 분석은 로컬에서 하고 앱을 외부로 올리지 않음
- Hopper(네이티브 심층 분석)는 설치하지 않음. JS/Electron·.NET 분석은 없이 동작
- 업데이트: `rea update` 후 이 단계를 다시 실행해 등록 갱신. 에이전트 재시작 필요

### graphify

- Setup: [scripts/setup_graphify.sh](scripts/setup_graphify.sh) ([graphify](https://github.com/Graphify-Labs/graphify)를 uv tool로 설치하고(PyPI 패키지명은 `graphifyy`, uv가 없으면 공식 설치 스크립트로 `~/.local/bin`에 함께 설치, sudo 없음), `graphify install --platform <이름>`으로 감지된 에이전트 전체에 스킬을 등록)
  - 다시 실행 시: `graphify` 명령이 있으면 설치는 건너뛰고 스킬 등록만 다시 맞춤
- 텔레메트리: 텔레메트리가 없음. 로컬 질의 로그(`~/.cache/graphify-queries.log`)는 `~/.zshrc`의 `GRAPHIFY_QUERY_LOG_DISABLE=1`로 끔
- 코드베이스를 지식 그래프로 바꿔 에이전트가 grep 대신 그래프에 질의하게 하는 도구. 코드 추출은 로컬에서 하고 LLM·API 키가 필요 없음
- 사용법: `graphify update <프로젝트 폴더>`로 그래프를 만들고, 에이전트에서는 `/graphify .`로 질의
- 산출물: 대상 폴더의 `graphify-out/` 아래 `graph.json`(노드·연결 데이터), `GRAPH_REPORT.md`(보고서), `graph.html`(브라우저 시각화)
- 업데이트: `uv tool upgrade graphifyy` 후 이 단계를 다시 실행해 스킬 갱신

### MarkItDown

- Setup: [scripts/setup_markitdown.sh](scripts/setup_markitdown.sh) ([MarkItDown](https://github.com/microsoft/markitdown)을 uv tool로 설치하고(PyPI `markitdown[pdf,docx,pptx,xlsx]==0.1.10`, uv가 없으면 공식 설치 스크립트로 `~/.local/bin`에 함께 설치, sudo 없음), PDF·오피스 문서를 마크다운으로 바꿔 에이전트에 읽히는 용도. `[all]`은 Azure·음성·유튜브 외부 연동이 함께 들어와 쓰지 않음)
  - 다시 실행 시: `markitdown` 명령이 있고 버전이 0.1.10이며 `ORT_DISABLE_TELEMETRY=1`이면 건너뜀(종료 코드 3). 빠진 부분만 복구
- 텔레메트리: MarkItDown 자체에는 없음. 의존성 magika가 쓰는 ONNX Runtime 텔레메트리가 기본 켜짐이라 `~/.zshrc`의 `ORT_DISABLE_TELEMETRY=1`로 끔
- 사용법: `markitdown <문서> -o <출력.md>`로 바꾼 뒤 마크다운을 에이전트에 줌
- 한계: HWP 미지원. 스캔본 PDF는 글자를 읽지 못하고, 그림·그래프가 많은 문서는 원본 확인이 필요함

### reason network

- Setup: [scripts/setup_reason_network.sh](scripts/setup_reason_network.sh) (Reason CLI를 macOS용 공식 스크립트로 `~/.local/bin/reason`에 설치하고 Reason Network에 가입, 첫 실행 시 브라우저 로그인 필요. 설치된 에이전트(Claude Code, OpenCode, Codex, Gemini CLI, Kilo, Cline CLI)에 Reason Network MCP 서버 `reason-network`를 등록. OpenClaw는 이 장비에 설치 모듈 없음)
  - 다시 실행 시: Reason CLI가 설치돼 있고 네트워크에 가입돼 있으며 로그인돼 있고, 설치된 에이전트 모두에 MCP가 등록돼 있으면 건너뜀. 빠진 부분만 설치·등록
- 텔레메트리: Reason CLI가 일일 사용량 집계를 기본으로 보고함. `~/.zshrc`의 `DO_NOT_TRACK=1`로 집계가 로컬에만 남게 함
- Reason Network로 팀원과 에이전트 세션을 공유하고, 다른 장비의 에이전트와 협업할 수 있음
- 사용법: `reason network who`로 팀 확인, `reason network invite`로 가입 링크 공유

### humanizer

- Setup: [scripts/setup_humanizer.sh](scripts/setup_humanizer.sh) ([blader/humanizer](https://github.com/blader/humanizer) 스킬을 `npx skills`로 프로젝트 범위로 설치해 저장소 `.agents/skills/humanizer`에 둠. Claude Code와 OpenCode에서 `/humanizer`로 사용, 다른 키는 그대로 둠)
- 저장소 포함: 현재 저장소 `.agents/skills/`([스킬 목록](../../.agents/skills/README.md))에는 없는 온디맨드 스킬임. 셋업 시 `npx skills`가 내려받아 프로젝트 범위 `.agents/skills/humanizer`에 설치함
- 다시 실행 시: 저장소 `.agents/skills/humanizer/SKILL.md`가 있으면 건너뜀. 새 버전이 필요하면 저장소 루트에서 `npx skills remove humanizer` 후 재실행
- 텔레메트리: 스킬 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행

### korean-humanizer

- Setup: [scripts/setup_korean_humanizer.sh](scripts/setup_korean_humanizer.sh) ([NomaDamas/k-skill](https://github.com/NomaDamas/k-skill)의 korean-humanizer 스킬을 `npx skills`로 프로젝트 범위로 설치해 저장소 `.agents/skills/korean-humanizer`에 둠. Claude Code와 OpenCode에서 `/korean-humanizer`로 사용. 한국어 글에서 AI 티가 나는 표현(번역체, AI 상투어 등)을 걷어내는 스킬)
- 저장소 포함: 현재 저장소 `.agents/skills/`([스킬 목록](../../.agents/skills/README.md))에는 없는 온디맨드 스킬임. 셋업 시 `npx skills`가 내려받아 프로젝트 범위 `.agents/skills/korean-humanizer`에 설치함
- 다시 실행 시: 저장소 `.agents/skills/korean-humanizer/SKILL.md`가 있으면 건너뜀. 새 버전이 필요하면 저장소 루트에서 `npx skills remove korean-humanizer` 후 재실행
- 텔레메트리: 스킬 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행

### find-skills

- Setup: [scripts/setup_find_skills.sh](scripts/setup_find_skills.sh) ([vercel-labs/skills](https://github.com/vercel-labs/skills)의 find-skills 스킬을 `npx skills`로 프로젝트 범위로 설치해 저장소 `.agents/skills/find-skills`에 둠. 에이전트가 skills.sh에서 설치할 스킬을 찾아 설치 수와 출처를 보고 추천하게 함)
- 저장소 포함: 현재 저장소 `.agents/skills/`([스킬 목록](../../.agents/skills/README.md))에는 없는 온디맨드 스킬임. 셋업 시 `npx skills`가 내려받아 프로젝트 범위 `.agents/skills/find-skills`에 설치함
- 다시 실행 시: 저장소 `.agents/skills/find-skills/SKILL.md`가 있으면 건너뜀. 새 버전이 필요하면 저장소 루트에서 `npx skills remove find-skills` 후 재실행
- 텔레메트리: 스킬 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행. 에이전트가 나중에 직접 돌리는 `npx skills find`에는 이 설정이 적용되지 않음
- 주의: 찾은 스킬은 에이전트 권한 전체로 실행된다. 외부 스킬의 출처·프롬프트 인젝션·과도한 권한 요구 검토 기준은 [SECURITY.md](../../SECURITY.md#외부-입력-방어)에 있다

### opencli

- Setup: [scripts/setup_opencli.sh](scripts/setup_opencli.sh) ([@jackwener/opencli](https://github.com/jackwener/opencli)를 npm으로 사용자 범위에 설치해 `opencli` 명령으로 사용, AI 에이전트용 스킬(opencli-browser 등)도 함께 전역 설치)
- 다시 실행 시: `opencli` 명령과 `~/.agents/skills/opencli-browser/SKILL.md`가 모두 있으면 건너뜀. 빠진 부분만 설치
- 텔레메트리: 확장 개인정보 문서 기준 애널리틱스·텔레메트리가 없어 끌 것이 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행

### agent-browser

- Setup: [scripts/setup_agent_browser.sh](scripts/setup_agent_browser.sh) ([vercel-labs/agent-browser](https://github.com/vercel-labs/agent-browser)를 npm으로 사용자 범위에 설치해 `agent-browser` 명령으로 사용, `agent-browser install`로 Chrome for Testing을 받고, AI 에이전트용 스킬도 함께 전역 설치. Claude Code는 플러그인 `agent-browser@agent-browser`로 설치)
- 다시 실행 시: `agent-browser` 명령과 `~/.agents/skills/agent-browser/SKILL.md`, Claude Code 플러그인이 모두 있으면 건너뜀. 빠진 부분만 설치
- 텔레메트리: 텔레메트리가 없어 끌 것이 없음

<!--
### tailscale

- 설치 중 sudo 권한을 요구해서 이 장비에서는 쓸 수 없음
- Setup: [scripts/setup_tailscale.sh](scripts/setup_tailscale.sh) (Mac App Store판 앱이 설치돼 있고 미연결 상태일 때 Vaultwarden의 `Tailscale Auth Key` 항목으로 연결. 미설치면 공식 [Tailscale 앱](https://apps.apple.com/app/tailscale/id1475387142) 링크를 안내)
- 다시 실행 시: 앱이 미설치됐거나 터미널이 없으면 건너뜀. 이미 연결돼 있으면 Vaultwarden을 열지 않고 건너뜀
- 키 준비: Vaultwarden에 `Tailscale Auth Key`라는 항목을 만들고 password 필드에 짧은 만료의 일회용 Tailscale 인증 키를 저장. 사용된 키는 자동 무효화되므로 다시 인증할 때 새 키로 교체
- 키는 `.env`에 복사하지 않으며, 연결 중 권한 제한 임시 파일로만 전달하고 삭제
-->

<!--
### codyssey proxy

- Setup: [scripts/setup_codyssey_proxy.sh](scripts/setup_codyssey_proxy.sh) (Codyssey 게이트웨이 앞단의 통합 프록시, `~/.codyssey-proxy/`에 설치)
  - `~/.codyssey-proxy/.env`가 없으면 예시 파일을 복사하고 건너뜀 (CODYSSEY_OPENAI_API_KEY 채운 뒤 재실행)
  - `CODYSSEY_OPENAI_API_KEY`가 비어 있으면 건너뜀
  - Python 3가 없으면 실패
  - `tools/codyssey/codyssey-proxy`를 pip으로 editable 설치, `~/.claude/settings.json`을 프록시 주소(`http://localhost:8082`)와 새 모델 ID(`claude-opus-4-8`, `claude-haiku-4`)로 갱신
  - 기존 `~/.codyssey-proxy/.env`의 `BIG_MODEL`·`SMALL_MODEL`도 새 모델 ID로 맞춤 (키는 그대로 둠)
  - LaunchAgent(`com.silent.codyssey-proxy`) 등록으로 자동 시작, 즉시 실행
  - 재실행 시: 키가 있고 설정이 같으면 LaunchAgent 재로드 후 상태 확인
-->

### codyssey claude

- Setup: [scripts/setup_codyssey_claude.sh](scripts/setup_codyssey_claude.sh) (`~/.claude/settings.json`의 `env`를 Codyssey 공개 API로 설정: `ANTHROPIC_BASE_URL=https://copa.codyssey.kr`, `ANTHROPIC_MODEL=claude-opus-4-8`, `ANTHROPIC_SMALL_FAST_MODEL=claude-haiku-4`. 다른 키는 그대로 둠)
  - `ANTHROPIC_API_KEY`가 실제 키(`sk-…` 등)면 키 입력을 건너뜀
  - 키가 없거나 `<virtual-key>` 같은 자리표시자면 브라우저에 마스킹된 입력창(눈 아이콘으로 값 보기)을 띄워 저장(엔터/저장 버튼). python3 필요
  - 입력창 옆 `건너뛰기`를 누르면 키를 저장하지 않고 SKIP으로 끝나 다음 모듈을 계속 실행함. 나중에 이 단계를 다시 실행해 키를 추가할 것
  - `setup_codyssey_proxy` 다음에 실행되어, 프록시가 쓴 설정을 직접 연결 설정으로 덮어씀
- 다시 실행 시: 실제 키가 있고 base URL·모델이 모두 같으면 건너뜀

### 텔레그램 알림

- Setup: [scripts/notify_telegram.sh](scripts/notify_telegram.sh) (공용 [`tools/silent-hub/agent-bridge/telegram/telegram_bridge.py`](../../tools/silent-hub/agent-bridge/telegram/README.md) `--send` 래퍼, Python 미설치 시 `curl` 폴백)
  - 메시지 형식: `[<호스트>][<에이전트>] <내용>` (4096자를 넘으면 자름)
  - 설정: 우선순위 ① Bitwarden 항목 `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` → ② `devices/imac-27-2019/.env`
  - `getUpdates` 폴링은 `silent-oracle-1` 1곳에서만 실행 (중복 폴링 시 409 충돌)
  - 전송에 실패해도 경고만 남기고 종료 코드 0을 돌려줌 (알림이 작업을 막지 않게)
  - 다시 실행 시: 해당 없음 (보낼 때마다 실행)

```bash
bash scripts/notify_telegram.sh "setup finished" opencode
```

## 애드온 등록 대상 정본

애드온 모듈이 어느 에이전트에 등록하는지의 정본 표다. 감지는 설정 폴더가 아니라 실행 파일 존재 기준이다(`scripts/lib.sh`의 `agent_exe_path`). 설정 폴더만 있고 실행 파일이 없으면 등록을 건너뛰고 경고를 남긴다.

| 애드온 | 등록 대상 | 비고 |
| --- | --- | --- |
| Superpowers·Ponytail·Anthropic 스킬 | Claude Code, OpenCode, Kilo | 다른 에이전트용 플러그인·스킬 경로가 확인되지 않아 제외 |
| Humanizer·korean-humanizer·find-skills | 저장소 `.agents/skills` (프로젝트 범위, 온디맨드 설치) | 에이전트별 등록 없음. 공용 스킬 폴더를 읽는 에이전트가 사용. 저장소에 기본 포함되지 않고 셋업 시 `npx skills`로 내려받음 |
| Claude Code Setup | Claude Code | Claude Code 전용 플러그인 |
| Chrome DevTools·Context7·Playwright MCP | Claude Code, OpenCode, Codex, Gemini CLI, Kilo | Cline·Antigravity·Kiro·Freebuff·Hermes는 MCP 등록 경로를 공식 문서로 확인하기 전에는 제외 |
| REA | REA CLI가 감지하는 에이전트 전체 | 감지·등록을 REA CLI에 위임 (`rea setup --all-detected`) |
| graphify | Claude Code, Codex, OpenCode, Kilo, Gemini CLI, Antigravity CLI, Cursor, Copilot, 공용 agents | graphify가 지원하는 hermes·kiro 플랫폼은 대상 확대라 별도 결정 후 추가 |
| agent-browser | 전역 스킬 (`-a '*'`), Claude Code 플러그인 | |
| OpenCLI | 없음 | 도구 설치와 전역 스킬만 |
| Reason Network | Claude Code, OpenCode, Codex, Gemini CLI, Kilo, Cline CLI | Antigravity CLI는 MCP 등록 미지원이라 경고 후 건너뜀 |
