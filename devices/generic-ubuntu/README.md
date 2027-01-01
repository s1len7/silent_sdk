# generic-ubuntu

제조사/모델: 임의 Linux PC (사용 사례: 빌려 쓰는 PC, 잠깐 쓰는 장비, 저사양 장비의 최소 설치, 내 장비의 최소 설치)
지원 OS: Ubuntu/Debian 계열
사양: 최소 사양 (AI 코딩 CLI 설치용)

## 기능

- Setup: [setup.sh](setup.sh) (전체 모듈 실행)
- 파일 없이 실행하면 git을 설치하고 저장소를 `~/silent_sdk`에 받은 뒤(이미 받았으면 `git pull`) 그 안의 `setup.sh`를 실행
- 이미 클론되어 있으면: `bash ~/silent_sdk/devices/generic-ubuntu/setup.sh`
- 다시 실행 시: 이미 설정된 모듈은 건너뛰고, 실패/누락된 부분만 진행
- 로그: `logs/generic-ubuntu-<yyyyMMdd-HHmmss>/` (`setup.log`, `*-install.log`)

```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-ubuntu/setup.sh | bash
```

### git
- Setup: [scripts/setup_git.sh](scripts/setup_git.sh) (사용자 범위 위주 설정)
- 다시 실행 시: Git이 설치돼 있고 아래 전역 설정이 모두 같으면 건너뜀. 설치만 돼 있으면 빠진 설정만 적용
- 전역 설정: `user.name`, `user.email`(GitHub noreply 주소로 비식별화), `init.defaultBranch=main`(새 저장소 첫 브랜치), `fetch.prune=true`(원격에서 지운 브랜치 정리), `pull.rebase=true` · `rebase.autoStash=true`(pull 시 직선 이력 유지 · 미커밋 수정 자동 보관/복원)

### vscode
- Setup: [scripts/setup_vscode.sh](scripts/setup_vscode.sh) (가능하면 사용자 단위로 설치)
- 다시 실행 시: `code` 명령 사용 가능 여부 확인

### opencode
- Setup: [scripts/setup_opencode.sh](scripts/setup_opencode.sh) (공식 설치 스크립트로 OpenCode v2를 `~/.opencode/bin`에 설치)
- 다시 실행 시: v2 실행 파일이 있으면 건너뜀

### korean-input
- Setup: [scripts/setup_korean_input.sh](scripts/setup_korean_input.sh) (Ubuntu 한글 입력: 빠진 패키지만 설치 후 입력 소스에 hangul 추가)
- 다시 실행 시: ibus/ibus-hangul/fonts-nanum 설치 여부와 GNOME 입력 소스(`org.gnome.desktop.input-sources`)에 hangul이 있는지 확인

### 텔레그램 알림
- Setup: [scripts/notify_telegram.sh](scripts/notify_telegram.sh) (알림 전용 봇으로 메시지 전송, 설치 없이 바로 실행)
- 메시지 형식: `[<호스트>][<에이전트>] <내용>` (4096자를 넘으면 자름)
- 설정: `devices/generic-ubuntu/.env`의 `TELEGRAM_NOTIFY_BOT_TOKEN`, `TELEGRAM_NOTIFY_CHAT_ID` ([.env.example](.env.example) 참고)
- 알림 봇은 발신 전용이므로 이 토큰으로 `getUpdates`를 호출하지 말 것 (폴러를 띄우면 409 충돌)
- 전송에 실패해도 경고만 남기고 종료 코드 0을 돌려줌 (알림이 작업을 막지 않게)
- 다시 실행 시: 해당 없음 (보낼 때마다 실행)

```bash
bash scripts/notify_telegram.sh "setup finished" opencode
```


### Tailscale

- [Tailscale](https://tailscale.com) 클라이언트 설치와 tailnet 로그인 ([GitHub](https://github.com/tailscale/tailscale), 라이선스 BSD-3-Clause)
- Setup: [scripts/setup_tailscale.sh](scripts/setup_tailscale.sh) (공식 apt 저장소 `pkgs.tailscale.com` 등록 후 `tailscale` 설치, `tailscaled` 서비스 실행, 로그인)
  - 다시 실행 시: `tailscale` 패키지가 설치돼 있고 `tailscaled`가 실행 중이고 로그인돼 있으면 건너뜀 (`SKIP_EXIT=3`)
- 로그인: `.env`의 `TS_AUTHKEY`가 있으면 그 키로 자동 로그인, 없으면 터미널에 뜬 URL을 브라우저에서 열어 로그인 ([.env.example](.env.example) 참고)
  - 키도 터미널도 없으면 로그인만 건너뜀 (SKIP). 나중에 `sudo tailscale up`으로 로그인
- 업데이트는 apt로 받음 (`sudo apt update && sudo apt upgrade`)


## 반납 전 정리 (Cleanup)

설치된 프로그램(git, VS Code, OpenCode CLI 등)은 유지하고, `silent_sdk` 저장소와 개인/비공개 정보(`.env`, GitHub 토큰 파일 `~/.gh_token`)만 정리합니다.

브라우저(Chrome, Edge, Chromium, Firefox)의 모든 계정도 로그아웃합니다. 프로필마다 쿠키·세션·저장된 비밀번호·브라우저 계정 토큰·사이트 저장소만 지우고 북마크·기록·확장은 남깁니다. 실행 중인 브라우저는 확인(y/N) 후 종료합니다.

```bash
# 저장소 외부에서 실행 권장
cd ..
./silent_sdk/devices/generic-ubuntu/setup.sh --cleanup

# 실제 삭제 없이 확인만
./silent_sdk/devices/generic-ubuntu/setup.sh --cleanup --dry-run

# 확인 없이 강제 실행 (주의)
./silent_sdk/devices/generic-ubuntu/setup.sh --cleanup --force
```

주의: 저장소 루트 전체를 삭제합니다. 본 스크립트는 설치된 패키지는 제거하지 않습니다.

