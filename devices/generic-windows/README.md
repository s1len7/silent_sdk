# generic-windows

제조사/모델: 임의 Windows PC (사용 사례: 빌려 쓰는 PC, 잠깐 쓰는 장비, 저사양 장비의 최소 설치, 내 장비의 최소 설치. 관리자 권한이 필요한 기능은 권한이 있을 때만 적용하고 없으면 건너뜀)
지원 OS: Windows 10 이상 (계정 권한에 따라 동작이 달라짐. 관리자 계정이면 관리자 단계 7개(RDP·OpenSSH·Tailscale·RaiDrive·시간 동기화·절전·한국어 언어)를 UAC 팝업 1회로 한 번에 승격해 적용하고, 일반 계정이면 팝업 없이 그 단계들을 자동으로 건너뜀. 나머지 단계는 관리자 권한 없이 per-user로 적용)
사양: 최소 사양 (AI 코딩 CLI 설치용)

## 기능

- Setup: [setup.cmd](setup.cmd) (core, 명령 프롬프트 전용), [setup.ps1](setup.ps1) (lite·standard·complete 전체 모듈 실행)
- 다시 실행 시: 이미 설정된 모듈은 건너뛰고, 실패/누락된 부분만 진행
- 로그: `logs/generic-windows-<yyyyMMdd-HHmmss>/` (`setup.log`, `*-install.log`). 로그 전송은 opt-in이다. `.env`(또는 환경변수)에 `SILENT_INBOX_URL`·`SILENT_INBOX_TOKEN`·`SILENT_SDK_LOG_PUBKEY`(수신 공개키의 base64 RSA 모듈러스)를 모두 지정한 경우에만 실패 시 암호화 묶음(setup.log와 설치 로그, 비밀값 가리기 후 암호화)을 설정된 수신 전용 HTTPS 엔드포인트로 보내고, 실패가 없으면 전송할지 물어본다(기본 no). 설정이 없으면 전송하지 않고 로컬 로그만 남긴다 ([scripts/setup-log-shipper.ps1](scripts/setup-log-shipper.ps1)). 전송이 안 되면 사용자 폴더 대기열(최대 10건, 7일)에 남고 다음 실행 때 재전송하며, 로그인 시 재전송 예약 작업은 기본으로 만들지 않고 `setup-log-shipper.ps1 -EnableLogonRetryTask` 선택 옵션으로만 켤 수 있으며, 접수 응답을 확인한 뒤에만 대기열에서 지움. 화면에 표시되는 접수 코드를 알려 주면 해당 로그를 골라 읽을 수 있음 (쓰기 전용 토큰이라 보낸 로그를 읽을 수는 없음). 보조로 `SILENT_LOG_SENDM8_FORM`을 지정한 경우에만 전송 실패 시 sendm8 폴백을 사용한다.

core (lite 아래 단계. PowerShell이 열리지 않는 장비용으로 명령 프롬프트에서만 실행. MinGit·Zed·OpenCode·DuckChat·탐색기 설정만 설치하고, Zed에는 OpenCode 에이전트 등록과 cmd 터미널 지정을 넣음. RDP·OpenSSH·UPnP·시간 동기화·절전·Tailscale·RaiDrive·한국어·VS Code 제외. 관리자 권한 불필요, 전부 per-user 설치. JSON 설정 병합용으로 고정 버전 jq를 임시 폴더에 받아 스크립트에 고정한 SHA-256과 대조 후 쓰고 지움. Git 전역 신원 설정과 탐색기 Git 메뉴 제거, 탐색기 설정 변경 시 탐색기 1회 재시작을 포함. DuckChat은 Chrome/Chromium 115 이상이 필요하고 Duck.ai 약관은 설정에 사전 수락으로 넣음. 64비트 Windows 10 이상 전용):

```bat
curl.exe -fL -o "%TEMP%\silent-sdk-generic-windows-setup.cmd" https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.cmd && "%TEMP%\silent-sdk-generic-windows-setup.cmd"
```

확인만 하려면 내려받은 파일에 `/dryrun`을 붙여 실행합니다. `/dryrun`은 설정을 바꾸지 않습니다. core는 저장소를 복제하지 않고 로그 자동 전송도 하지 않으며, OpenCode의 Gemini 키와 에이전트 규칙은 넣지 않습니다. JSON 설정을 바꿀 때는 원본을 같은 폴더에 `.silent-sdk-bak` 파일로 남깁니다.

lite (기본값, Zed 편집기. Tailscale·RaiDrive·한국어·VS Code 제외):

```powershell
irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1 | iex
```

standard (Tailscale·RaiDrive·한국어·VS Code 포함):

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1))) -Profile standard
```

complete (standard + VS Code 확장):

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1))) -Profile complete
```

### rdp
- Setup: [scripts/setup-rdp.ps1](scripts/setup-rdp.ps1) (Windows 공통 스크립트, desktop·thinkpad-s2-2g도 사용. 원격 데스크톱 호스트 켜기. Pro 이상 에디션과 관리자 권한이 있을 때만 적용하고, Home 에디션이거나 관리자 계정이 없으면 건너뜀. 관리자 계정인데 승격 안 된 세션이면 UAC 승인 후 관리자 권한으로 다시 실행. NLA를 켬)
- 다시 실행 시: RDP가 이미 켜져 있고 NLA와 방화벽 규칙까지 있으면 건너뜀

### openssh
- Setup: [scripts/setup-openssh-server.ps1](scripts/setup-openssh-server.ps1) (OpenSSH 서버 켜기. 공식 Win32-OpenSSH zip으로 설치. 관리자 권한이 있을 때만 적용하고, 관리자 계정이 없으면 건너뜀. 관리자 계정인데 승격 안 된 세션이면 UAC 승인 후 관리자 권한으로 다시 실행. 관리자 SSH 공개키는 기본으로 등록하지 않는다(안전 기본값). 필요할 때만 `-GithubUser` 또는 `OPENSSH_GITHUB_USER`(GitHub `https://github.com/<user>.keys`의 Ed25519 키를 `github:<user>` 태그로 등록)와 `-AuthorizedKey` 또는 `OPENSSH_AUTHORIZED_KEY`(OpenSSH 공개키 한 줄 이상, `;` 또는 줄바꿈 구분, `silent-sdk-authorized` 태그로 등록)로 지정하며, 값은 환경변수나 저장소 `.env`에서도 읽는다. 기본 셸은 PowerShell. `-Cleanup`은 이 스크립트가 등록한 관리 키만 골라 지움, 임시 로컬 관리자 계정 agent는 기본으로 만들지 않고 `-CreateAgentAccount`를 줄 때만 생성(키 로그인용, 정리 시 삭제))
- 다시 실행 시: 서버가 켜져 있고 자동 시작·방화벽·기본 셸·(키를 지정한 경우) 등록된 키가 현재 설정과 모두 같으면 건너뜀. 키를 지정하지 않으면 기존 키는 그대로 두고 키 등록만 건너뜀

### tailscale
- Setup: [scripts/setup-tailscale.ps1](scripts/setup-tailscale.ps1) (Windows 공통 스크립트. Tailscale 설치와 서비스 시작. `-Profile standard` 이상에서만 실행하고 lite에서는 건너뜀. 공식 MSI로 설치. 관리자 권한이 필요해, 관리자 계정인데 승격 안 된 세션이면 UAC 창을 띄워 다시 실행하고, 관리자 권한이 없으면 건너뜀. 로그인은 사용자 단계라 설치와 로그인 안내까지만 하고, 로그인 안 된 상태는 로그에 남김)
- 다시 실행 시: 설치돼 있고 서비스가 실행 중이며 PATH에 있고 연결(backend Running)까지 돼 있으면 건너뜀. 빠진 부분만 복구

### raidrive
- Setup: [scripts/setup-raidrive.ps1](scripts/setup-raidrive.ps1) (RaiDrive 설치만 하고 로그인과 드라이브 추가는 사용자 단계. `-Profile standard` 이상에서만 실행하고 lite에서는 건너뜀. 선행 조건인 .NET Desktop Runtime 10이 없으면 Microsoft 공식 설치 파일로 먼저 설치한 뒤, 공식 다운로드 페이지에서 현재 MSI를 찾아 조용히 설치. 설치 뒤 WinFsp 등록은 최대 30초까지 다시 확인함. WinFsp 드라이버 때문에 관리자 권한이 필요해, 관리자 계정인데 승격 안 된 세션이면 UAC 창을 띄워 다시 실행하고, 관리자 권한이 없으면 건너뜀. NAS 주소와 계정은 저장하지 않음)
- 다시 실행 시: RaiDrive와 WinFsp와 .NET Desktop Runtime 10이 모두 설치돼 있으면 건너뜀. .NET만 없으면 .NET만 설치하고, WinFsp만 없으면 MSI를 다시 실행해 복구

### time-sync
- Setup: [scripts/setup-time-sync.ps1](scripts/setup-time-sync.ps1) (Windows 공통 스크립트, desktop·thinkpad-s2-2g·titan-s260도 사용. 인터넷 시간 동기화. 관리자 권한이 없으면 상태만 보고하고 건너뜀)
- 다시 실행 시: 이미 동기화 설정이 돼 있고 최근 24시간 안에 동기화됐으면 건너뜀

### power
- Setup: [scripts/setup-power.ps1](scripts/setup-power.ps1) (Windows 공통 스크립트, desktop·thinkpad-s2-2g·titan-s260도 사용. 절전 진입과 최대 절전을 꺼서 헤드리스 장비가 원격 접속 중 잠들지 않게 함. 배터리 장비는 전원 연결 시 절전만 끄고 배터리 절전은 그대로 둠. 디스크 끄기는 건드리지 않음. 관리자 권한이 없으면 상태만 보고하고 건너뜀)
- 다시 실행 시: 절전이 이미 꺼져 있고 최대 절전도 꺼져 있으면 건너뜀

### korean-language
- Setup: [scripts/setup-korean-language.ps1](scripts/setup-korean-language.ps1) (`-Profile standard` 이상에서만 실행하고 lite에서는 건너뜀. 표시 언어가 한국어가 아니면 한국어 언어팩을 설치해 표시 언어를 한국어로 바꾸고, 입력 언어에 한국어가 없으면 한국어 입력을 추가. Windows 10 20H2 이상과 Windows 11은 Install-Language, 그보다 오래된 Windows 10은 Language.Basic 기능으로 설치하며 언어팩 다운로드는 보통 5~15분 걸려 진행 시간을 15초마다 출력. 언어팩 설치는 관리자 권한이 있을 때만 적용하고 없으면 입력만 적용한 뒤 건너뜀. Home Single Language 에디션은 표시 언어를 바꿀 수 없어 입력만 적용. 표시 언어 변경은 로그아웃 후 다시 로그인해야 적용됨)
- 다시 실행 시: 표시 언어가 이미 한국어이고 입력 언어에 한국어가 있으면 건너뜀. 하나만 돼 있으면 빠진 부분만 적용

### upnp-ssh
- Setup: [scripts/setup-upnp-ssh.ps1](scripts/setup-upnp-ssh.ps1) (UPnP 포트포워딩. 기본으로 열지 않고 `-OpenExternalPort`를 줄 때만 외부 2222를 이 장비 SSH 22로 연결. 관리자 권한과 공유기 로그인 불필요. 규칙이 이미 있으면 건너뜀)
- 다시 실행 시: 규칙이 이미 있으면 건너뜀

### desktop-icons
- Setup: [scripts/setup-desktop-icons.ps1](scripts/setup-desktop-icons.ps1) (Windows 공통 스크립트, desktop·titan-s260도 사용. 바탕화면 아이콘 5개 표시. 현재 사용자 설정이라 관리자 권한 불필요)
- 다시 실행 시: 아이콘이 이미 표시돼 있으면 건너뜀

### explorer-startup
- Setup: [scripts/setup-explorer-startup.ps1](scripts/setup-explorer-startup.ps1) (Windows 공통 스크립트, desktop·thinkpad-s2-2g·titan-s260도 사용. 탐색기 시작 위치를 내 PC로. 현재 사용자 설정이라 관리자 권한 불필요)
- 다시 실행 시: 이미 내 PC로 돼 있으면 건너뜀

### hidden-files
- Setup: [scripts/setup-show-hidden-files.ps1](scripts/setup-show-hidden-files.ps1) (Windows 공통 스크립트, desktop·thinkpad-s2-2g·titan-s260도 사용. 숨김 파일·폴더 표시. 현재 사용자 설정이라 관리자 권한 불필요)
- 다시 실행 시: 이미 표시로 돼 있으면 건너뜀

### file-extensions
- Setup: [scripts/setup-show-file-extensions.ps1](scripts/setup-show-file-extensions.ps1) (Windows 공통 스크립트, desktop·thinkpad-s2-2g·titan-s260도 사용. 알려진 파일 형식 확장명 표시. 현재 사용자 설정이라 관리자 권한 불필요)
- 다시 실행 시: 이미 표시로 돼 있으면 건너뜀

### explorer-terminal-here
- Setup: [scripts/setup-explorer-terminal-here.ps1](scripts/setup-explorer-terminal-here.ps1) (Windows 공통 스크립트, desktop도 사용. 폴더·폴더 빈 곳·드라이브 오른쪽 버튼 메뉴에 "여기서 PowerShell 열기"와 "여기서 명령 프롬프트 열기" 추가. 윈도우 10·11 모두 동작. 현재 사용자 설정이라 관리자 권한 불필요. 탐색기를 재시작하지 않음)
- 다시 실행 시: 두 메뉴 6곳이 모두 등록돼 있으면 건너뜀, 한쪽만 있으면 빠진 쪽만 복구
- 원복: 아래 명령으로 넣은 키만 제거해 이전 상태로 되돌림

```powershell
& "$HOME\silent_sdk\devices\generic-windows\scripts\setup-explorer-terminal-here.ps1" -Remove
```


### git
- Setup: [scripts/setup-git.ps1](scripts/setup-git.ps1) (`-Edition` 파라미터로 설치 형태를 고름. 기본값 `Full`은 Git Bash 포함 정식판(PortableGit)을, `MinGit`은 Git Bash·GUI·자격 증명 관리자 없는 핵심 명령만 있는 최소판을 공식 릴리스에서 per-user 설치. generic-windows는 lite 프로필에서 `MinGit`, standard·complete 프로필에서 `Full`로 실행하고, desktop은 `Full`로 실행. 탐색기 오른쪽 버튼 메뉴 제거. Windows 공통 스크립트, desktop·titan-s260·thinkpad-s2-2g도 사용)
- 다시 실행 시: 요청한 형태를 만족하는 Git이 설치돼 있고 아래 전역 설정이 모두 같으면 건너뜀. `Full` 요청에 MinGit만 있으면 건너뛰지 않고 정식판을 그 위에 설치해 교체함. `MinGit` 요청에 정식판이 있으면 그대로 인정하고 낮추지 않음. 설치만 돼 있으면 빠진 설정만 적용
- 전역 설정: `user.name`, `user.email`(GitHub noreply 주소로 비식별화), `init.defaultBranch=main`(새 저장소 첫 브랜치), `fetch.prune=true`(원격에서 지운 브랜치 정리), `pull.rebase=true` · `rebase.autoStash=true`(pull 시 직선 이력 유지 · 미커밋 수정 자동 보관/복원)

### zed
- Setup: [scripts/setup-zed.ps1](scripts/setup-zed.ps1) (공식 GitHub 릴리스 설치 파일로 per-user 설치, 관리자 권한 불필요. 가벼운 편집기라 lite 프로필의 기본 편집기이며, 에이전트 패널에서 ACP로 Claude·Codex·OpenCode 등을 붙여 쓸 수 있음. 사용자 설정 `%APPDATA%\Zed\settings.json`에 텔레메트리 끄기, 모든 폴더 신뢰(`session.trust_all_worktrees`), 온보딩 배너 숨김, 터미널 패널 시작 시 열기(`terminal.starts_open`)를 넣고, 시작 메뉴 바로가기가 `~/silent_sdk`를 기본 폴더로 열게 함. core의 [setup.cmd](setup.cmd)는 여기에 OpenCode 에이전트 등록과 cmd 터미널 지정까지 넣음)
- 다시 실행 시: Zed가 설치돼 있고 위 기본값이 모두 들어가 있으면 건너뜀(바로가기는 매번 맞춤)

### vscode
- Setup: [scripts/setup-vscode.ps1](scripts/setup-vscode.ps1) (`-Profile standard` 이상에서만 실행하고 lite에서는 건너뜀. 관리자 세션이어도 per-user 설치, 탐색기 오른쪽 버튼 메뉴 제거. Windows 공통 스크립트, desktop·thinkpad-s2-2g도 사용. 관리자 권한 세션이면 시스템 전체 설치, 아니면 사용자 범위 설치)
- 다시 실행 시: VS Code 설치 여부 확인

### vscode-settings
- Setup: [scripts/setup-vscode-settings.ps1](scripts/setup-vscode-settings.ps1) (Windows 공통 스크립트, desktop·thinkpad-s2-2g도 사용, 사용자 설정 `%APPDATA%\Code\User\settings.json`에 `telemetry.telemetryLevel: "off"`(사용 데이터 전송 끄기)를 넣음, 다른 설정·주석은 그대로 둠)
- 다시 실행 시: 값이 이미 `"off"`이면 건너뜀. 다른 값이면 그 값만 바꿈

### vscode-extensions
- Setup: [scripts/setup-vscode-extensions.ps1](scripts/setup-vscode-extensions.ps1) (VS Code 확장 설치. `-Profile complete`일 때만 실행하고, lite·standard에서는 건너뜀)
- 다시 실행 시: 확장이 모두 설치돼 있으면 건너뜀. 빠진 확장만 설치

### opencode
- Setup: [scripts/setup-opencode.ps1](scripts/setup-opencode.ps1) (Windows 공통 스크립트, desktop·thinkpad-s2-2g도 사용. 공식 독립 실행 파일 zip으로 OpenCode v2를 `~/.opencode/bin`에 설치하고 User PATH에 등록. Node.js 불필요. 배경 서비스를 로그온 자동시작 작업(`OpenCode Service`)으로 등록하고 바로 시작해, 부팅 뒤에도 폰 앱 페어링 주소가 살아 있게 함)
- 다시 실행 시: v2 실행 파일과 PATH 등록, 기본 모델·플러그인·대체 모델 설정과 로그온 자동시작 작업·배경 서비스 실행이 모두 같고, `.env`에 키가 있으면 Gemini 키가 사용자 환경 변수에 등록돼 있을 때 건너뜀


### nodejs
- Setup: [scripts/setup-nodejs.ps1](scripts/setup-nodejs.ps1) (Windows 공통 스크립트, desktop·550xda도 사용. 관리자 세션이면 nodejs.org 공식 MSI로 시스템 전체 설치, 아니면 공식 win-x64 zip을 `%LOCALAPPDATA%\Programs\nodejs`에 설치하고 사용자 PATH에 등록. lite·standard·complete 프로필 단계는 아니고, npm이 필요한 장비가 직접 호출)
- 다시 실행 시: Node.js 22 이상과 npm·npx가 동작하면 건너뜀. PATH만 빠졌으면 PATH만 복구

### diff2html
- Setup: [scripts/setup-diff2html.ps1](scripts/setup-diff2html.ps1) (Windows 공통 스크립트, desktop도 사용. npm `diff2html-cli` 최신 설치, 앞선 nodejs 단계 필요. `git diff`를 폰에서 보는 색상 HTML로 만드는 도구로, 사용법은 [tools/diff-html](../../tools/diff-html/README.md). 텔레메트리·광고·계정 없음. 프로필 단계는 아니고 쓰는 장비가 직접 호출)
- 다시 실행 시: `diff2html --version`이 동작하면 건너뜀

### scrcpy
- Setup: [scripts/setup-scrcpy.ps1](scripts/setup-scrcpy.ps1) (Windows 공통 스크립트, desktop도 사용. winget `Genymobile.scrcpy`와 `Google.PlatformTools`(adb) 설치. 안드로이드 폰 화면을 PC 창에 띄워 마우스·키보드로 제어하는 도구로, 텔레메트리·광고·계정 없음. 프로필 단계는 아니고 쓰는 장비가 직접 호출)
- 다시 실행 시: `scrcpy --version`과 `adb --version`이 모두 동작하면 건너뜀. 빠진 쪽만 설치
- 장비 연결: [tools/silent-hub/scrcpy/connect-scrcpy.ps1](../../tools/silent-hub/scrcpy/connect-scrcpy.ps1) 실행 (셋업이 아니라 평소 쓰는 도구라 silent-hub 서브모듈에 둠). 폰의 개발자 옵션에서 무선 디버깅을 켜고 PC와 같은 Wi-Fi에 두면 mDNS로 찾아 연결하고 scrcpy 창을 띄움. 처음 한 번은 폰의 "페어링 코드로 기기 페어링" 화면을 열어 두고 6자리 코드를 입력해야 하며, 이후에는 코드 없이 연결됨. `-Serial <시리얼에 포함된 글자>`로 시리얼에 그 글자가 포함된 폰만(자리수 제한 없음, 겹치면 전부 열림), `-Name <이름>`으로 창 제목 지정. USB 연결 폰도 무선 폰이 없을 때 사용. 충전 중에는 화면이 꺼지지 않게 유지(`--stay-awake`)해 화면 꺼짐으로 무선 연결이 끊기는 것을 막음. 마우스 오른쪽 클릭은 뒤로 가기, 가운데 클릭은 홈

### kilo-cli
- Setup: [scripts/setup-kilo-cli.ps1](scripts/setup-kilo-cli.ps1) (Windows 공통 스크립트, desktop·550xda도 사용. npm `@kilocode/cli` 최신 설치, 앞선 nodejs 단계 필요. 로그인 없이 익명 무료 모델 사용 가능, `~/.config/kilo/kilo.jsonc`에 텔레메트리 끄기를 넣음. 프로필 단계는 아니고 쓰는 장비가 직접 호출)
- 다시 실행 시: Kilo가 설치돼 있고 텔레메트리가 꺼져 있으면 건너뜀

### hermes-agent
- Setup: [scripts/setup-hermes-agent.ps1](scripts/setup-hermes-agent.ps1) (Windows 공통 스크립트, desktop도 사용. 공식 설치기로 `%LOCALAPPDATA%\hermes`에 설치하고 사용자 PATH 등록. 로그인·모델 설정은 하지 않고 hermes 바이너리도 실행하지 않음: 무료 체험(Free, start now)은 OS 사용자당 평생 1회라 사람이 터미널에서 `hermes setup`에 직접 답해야 시작됨. 텔레메트리는 hermes 실행 없이 `config.yaml`에 직접 써서 끔. 프로필 단계는 아니고 쓰는 장비가 직접 호출)
- 다시 실행 시: 설치돼 있고 사용자 PATH·실행 권한·텔레메트리 끄기가 모두 맞으면 건너뜀. 일부만 빠지면 그 부분만 복구(재설치 안 함)
- `-CheckOnly`는 부작용 없이 상태만 보고, `-SkipTrialGuide`는 체험 안내를 생략(desktop이 사용)

### copilot-cli
- Setup: [scripts/setup-copilot-cli.ps1](scripts/setup-copilot-cli.ps1) (Windows 공통 스크립트, desktop도 사용. winget `GitHub.Copilot` 설치, PowerShell 7이 없으면 `Microsoft.PowerShell`도 설치. `COPILOT_TELEMETRY_DISABLED=true`로 텔레메트리를 끔. 프로필 단계는 아니고 쓰는 장비가 직접 호출)
- 다시 실행 시: Copilot CLI와 PowerShell 7이 설치돼 있고 텔레메트리가 꺼져 있으면 건너뜀
- 로그인: 첫 실행 때 대화형 터미널에서 `copilot` 실행 후 `/login`. SSH 세션은 자격 증명 저장소를 읽지 못해 헤드리스 실행이 안 됨
- 학습 옵트아웃: 계정 설정이라 자동화 불가. [Copilot 설정](https://github.com/settings/copilot/features)에서 학습 사용을 끌 것

### wake-on-lan
- Setup: [scripts/setup-wake-on-lan.ps1](scripts/setup-wake-on-lan.ps1) (Windows 공통 스크립트, 550xda도 사용. 유선·무선 물리 랜카드의 매직 패킷·패턴 깨우기, 종료 상태(S5) 깨우기, 모던 스탠바이 깨우기를 켜고 빠른 시작을 끔. 무선 깨우기는 절전에서만 되고 종료 상태에서는 안 됨. 프로필 단계는 아니고 쓰는 장비가 직접 호출, 관리자 권한 필요)
- 다시 실행 시: 깨우기 설정이 모두 켜져 있고 빠른 시작이 꺼져 있으면 건너뜀

### optimization
- Setup: [scripts/setup-optimization.ps1](scripts/setup-optimization.ps1) (Windows 공통 스크립트, desktop·550xda도 사용. 잠금화면 위젯·팁, 시작·설정 제안과 광고, 자동 설치 제안 앱, 뉴스 피드, 검색창 웹 검색, Copilot, 광고 ID, Game DVR, 투명 효과를 끔. 현재 사용자 설정만 바꾸고 관리자 권한 불필요. 프로필 단계는 아니고 쓰는 장비가 직접 호출)
- 다시 실행 시: 설정이 모두 적용돼 있으면 건너뜀

### autologon
- Setup: [scripts/setup-autologon.ps1](scripts/setup-autologon.ps1) (Windows 공통 스크립트, desktop·550xda도 사용. Sysinternals Autologon으로 재부팅 후 자동로그인, Microsoft 계정도 됨. 비밀번호는 암호화 저장소에 들어가고 사용자가 직접 입력. 프로필 단계는 아니고 쓰는 장비가 직접 호출)
- 다시 실행 시: 자동로그인이 이미 켜져 있으면 건너뜀

### reason-network
- Setup: [scripts/setup-reason-network.ps1](scripts/setup-reason-network.ps1) (Windows 공통 스크립트, desktop·550xda도 사용. Reason CLI 설치와 네트워크 가입, Kilo·Cline·Devin·OpenClaw에 Reason Network MCP 등록. 첫 실행 때 브라우저 로그인. 프로필 단계는 아니고 쓰는 장비가 직접 호출)
- 다시 실행 시: 이미 가입돼 있고 MCP가 등록돼 있으면 건너뜀

### tailremote
- Setup: [scripts/setup-tailremote.ps1](scripts/setup-tailremote.ps1) (Windows 공통 스크립트, desktop·550xda도 사용. TailRemote 원격 데스크톱 호스트 설치. GitHub releases 최신 설치 파일을 SHA-256과 코드 서명 확인 후 설치하고 Tailscale Serve HTTPS 7443과 내부망 Direct Network 7444를 모두 켬. 방화벽 규칙은 LocalSubnet과 tailnet 범위로 좁히고, 잠금 화면·UAC에서도 키 입력이 되도록 Remote Unlock 보조 서비스를 켬. 프로필 단계는 아니고 쓰는 장비가 직접 호출, 관리자 권한 필요(관리자 계정이면 UAC 승인 후 다시 실행, 관리자 권한이 없으면 건너뜀))
- 다시 실행 시: 설치돼 있고 호스트가 Ready이고 Direct Network가 켜져 있고 방화벽 규칙이 좁혀져 있고 자동 시작이 등록돼 있고 Remote Unlock 서비스가 실행 중이면 건너뜀. 일부만 있으면 빠진 부분만 처리


### debug-inbox
- Setup: [scripts/setup-debug-inbox.ps1](scripts/setup-debug-inbox.ps1) (프로필 단계는 아니고, 전체 셋업이 FAIL로 끝나면 대화형 실행일 때만 자동으로 호출됨. 장비가 만든 일회용 코드로 디버그 세션을 등록하고 브라우저를 자동으로 열어, 로그인 안 된 장비에서도 PIN 입력 없이 디버깅 명령을 받아 복사할 수 있게 함. 주소는 `-InboxUrl` 또는 `SILENT_INBOX_URL`(환경변수나 저장소 `.env`)로 지정하며, `SILENT_INBOX_URL`과 `SILENT_INBOX_TOKEN`이 없으면 건너뜀(기본 주소 없음). 세션은 24시간 뒤 만료되고 자기 세션 메시지만 보임)
- 다시 실행 시: 건너뛰지 않고 새 일회용 세션을 발급함. 비대화형(SSH 등) 실행에서는 SKIP으로 남기고 브라우저를 열지 않음. 세션 발급에 실패해도 셋업 결과는 바뀌지 않음

## 반납 전 정리 (Cleanup)

설치된 프로그램(git, VS Code, OpenCode CLI 등)은 유지하고, `silent_sdk` 저장소와 개인/비공개 정보만 정리합니다. openssh 단계에서 등록한 관리 SSH 키도 함께 지웁니다.

브라우저(Chrome, Edge, Chromium, Firefox)의 모든 계정도 로그아웃합니다. 프로필마다 쿠키·세션·저장된 비밀번호·브라우저 계정 토큰·사이트 저장소만 지우고 북마크·기록·확장은 남깁니다. 실행 중인 브라우저는 확인(y/N) 후 종료합니다.

```powershell
# 저장소 외부에서 실행 권장
cd ..
.\silent_sdk\devices\generic-windows\setup.ps1 -Cleanup

# 실제 삭제 없이 확인만
.\silent_sdk\devices\generic-windows\setup.ps1 -Cleanup -DryRun

# 확인 없이 강제 실행 (주의)
.\silent_sdk\devices\generic-windows\setup.ps1 -Cleanup -Force
```

주의: 저장소 루트 전체를 삭제합니다. 본 스크립트는 설치된 패키지는 제거하지 않습니다.
