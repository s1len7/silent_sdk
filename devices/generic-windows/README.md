# generic-windows

제조사/모델: 임의 Windows PC (빌려쓰는 PC용)
지원 OS: Windows 10 이상
사양: 최소 사양 (AI 코딩 CLI 설치용)

## 기능

- Setup: [setup.ps1](setup.ps1) (전체 모듈 실행)
- 다시 실행 시: 이미 설정된 모듈은 건너뛰고, 실패/누락된 부분만 진행
- 로그: `logs/generic-windows-<yyyyMMdd-HHmmss>/` (`setup.log`, `*-install.log`)

### git
- Setup: [scripts/setup-git.ps1](scripts/setup-git.ps1) (Windows 공통 스크립트, desktop·titan-s260·thinkpad-s2-2g도 사용)
- 다시 실행 시: Git이 설치돼 있고 아래 전역 설정이 모두 같으면 건너뜀. 설치만 돼 있으면 빠진 설정만 적용
- 전역 설정: `user.name`, `user.email`(GitHub noreply 주소로 비식별화), `init.defaultBranch=main`(새 저장소 첫 브랜치), `fetch.prune=true`(원격에서 지운 브랜치 정리), `pull.rebase=false`(pull은 merge로 합침)

### vscode
- Setup: [scripts/setup-vscode.ps1](scripts/setup-vscode.ps1) (Windows 공통 스크립트, desktop·thinkpad-s2-2g도 사용)
- 다시 실행 시: VS Code 설치 여부 확인

### vscode-extensions
- Setup: [scripts/setup-vscode-extensions.ps1](scripts/setup-vscode-extensions.ps1) (Windows 공통 스크립트, desktop·thinkpad-s2-2g도 사용, 현재 사용자에 Python·Remote - SSH·Remote Explorer 확장 설치, 모두 Microsoft 인증 게시자)
- 다시 실행 시: 세 확장이 모두 설치돼 있으면 건너뜀. 빠진 확장만 설치

### vscode-settings
- Setup: [scripts/setup-vscode-settings.ps1](scripts/setup-vscode-settings.ps1) (Windows 공통 스크립트, desktop·thinkpad-s2-2g도 사용, 사용자 설정 `%APPDATA%\Code\User\settings.json`에 `telemetry.telemetryLevel: "off"`(사용 데이터 전송 끄기)를 넣음, 다른 설정·주석은 그대로 둠)
- 다시 실행 시: 값이 이미 `"off"`이면 건너뜀. 다른 값이면 그 값만 바꿈

### nodejs
- Setup: [scripts/setup-nodejs.ps1](scripts/setup-nodejs.ps1) (Windows 공통 스크립트, desktop·titan-s260·thinkpad-s2-2g도 사용. generic-windows에서는 `-UserScope`로 공식 win-x64 zip을 `%LOCALAPPDATA%\Programs\nodejs`에 관리자 권한 없이 설치하고 사용자 PATH에 등록)
- 다시 실행 시: Node.js 22 이상이고 `npm`이 실행되며 `npx.cmd`가 있고 PATH 등록이 모두 있으면 건너뜀. 설치 상태나 버전이 부족하면 설치·업그레이드하고, PATH가 빠졌으면 복구

### opencode
- Setup: [scripts/setup-opencode.ps1](scripts/setup-opencode.ps1) (Windows 공통 스크립트, desktop·thinkpad-s2-2g도 사용. Node.js는 앞선 nodejs 단계에서 준비하며, 이 스크립트는 Node.js를 설치하지 않고 npm이 없으면 nodejs 단계 실행을 안내하며 멈춤)
- 다시 실행 시: `opencode` 명령이 있고 기본 모델·플러그인·대체 모델 설정이 모두 같고, `.env`에 키가 있으면 Gemini 키도 등록돼 있을 때 건너뜀

```powershell
irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1 | iex
```

## 반납 전 정리 (Cleanup)

설치된 프로그램(git, VS Code, OpenCode CLI 등)은 유지하고, `silent_sdk` 저장소와 개인/비공개 정보만 정리합니다.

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
