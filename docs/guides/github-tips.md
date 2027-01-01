# GitHub 기능 치트시트

GitHub에서 기본 Git 저장소(코드 백업·버전 관리) 말고도 쓸 수 있는 기능을 쉬운 말로 정리하고, `silent_sdk` 저장소에서 실제로 쓰는지 적은 메모다. 위에서 아래로 갈수록 자주 쓰이고 중요한 기능 순서다. 확인 시점은 2027-01-02(KST), `main` `8592488`이고, 저장소 파일과 GitHub API로 확인한 사실만 적었다.

## 1티어 · 자주 쓰는 핵심 기능

### 1. Issues & Pull Requests (할 일 게시판 · 변경 검토)

- **쉬운 말**: Issues는 버그·요청을 적는 할 일 게시판, Pull Request(PR)는 수정안을 `main`에 합치기 전에 나란히 비교하고 승인받는 요청이다. 작성 중인 PR은 **Draft PR**(임시 상태)로 열어 둘 수 있고, 자동 검사가 통과하면 **Auto-merge**로 자동으로 합치게 할 수 있다. 합칠 PR이 여러 개면 **Merge Queue**가 줄을 세워 순서대로 검사·병합한다. **Labels**는 색깔 꼬리표, **Milestones**는 목표 시점 묶음이다.
- **우리 저장소**: Issues·PR 사용 중. 이슈 양식은 `.github/ISSUE_TEMPLATE/`(버그 신고 `bug_report.yml`, 기능 요청 `feature_request.yml`)에 있다. PR 템플릿 파일은 없다. 새 이슈·PR에는 `silent-sdk-bot`이 `triage` 라벨과 안내 댓글을 단다. Auto-merge는 Dependabot PR에만 쓰고(`dependabot-auto-merge.yml`), Merge Queue·Milestone은 미사용이다(마일스톤 0개, 라벨 16개).

### 2. GitHub Actions (자동 검사·배포 로봇)

- **쉬운 말**: 코드를 올리거나 PR을 만들 때마다 정해 둔 일(테스트, 보안 검사, 태그 찍기)을 자동으로 실행하는 로봇. 설정 파일은 `.github/workflows/`에 두고, 공개 저장소는 무료다.
- **우리 저장소**: 워크플로 7개 사용 중. `static-checks`(정적 검사·유닛 테스트), `security`(gitleaks·bandit·agentaudit·zizmor), `codeql`, `lychee`(주 1회 외부 링크 검사), `silent-sdk-bot`(새 이슈·PR 안내), `version-tag`(`main` 푸시마다 CalVer 태그), `dependabot-auto-merge`.

### 3. GitHub Secrets (비밀값 금고)

- **쉬운 말**: 저장소 안에 비밀값(토큰·API 키·비밀번호)을 암호화해서 숨겨 두는 금고.
- **위치**: 저장소 → Settings → Secrets and variables → Actions
- **특징**: 저장한 값은 다시 볼 수 없고 덮어쓰기·삭제만 된다. 실행 로그에 같은 값이 찍히면 `***`로 자동 마스킹된다. 공개 저장소여도 값은 공개되지 않고 Actions 실행 안에서만 읽히며, 공개 저장소는 무료다.
- **한계**: **GitHub Actions(자동 검사·배포) 전용**이다. `desktop`·`550xda`·NAS 같은 내 장비에서 로컬 `.env`처럼 직접 꺼내 쓰는 용도로는 쓸 수 없다.
- **역할 구분**:

| 쓰는 곳 | 보관 위치 |
| --- | --- |
| 내 장비(`desktop`·`550xda`·NAS)에서 실행하는 비밀값 | **Vaultwarden** (장비는 Bitwarden CLI·`.env`로 읽음) |
| GitHub 자동화(CI·배포)가 쓰는 비밀값 | **GitHub Secrets** |
| 비밀값 없는 예시 설정 | `.env.example`·`*.example.*` (저장소에 커밋) |

- **우리 저장소**: 워크플로에 직접 넣은 비밀값은 없고, GitHub가 실행마다 자동 발급하는 `GITHUB_TOKEN`만 쓴다(`security.yml`·`dependabot-auto-merge.yml`). 커스텀 Secrets 등록 목록은 조회 권한이 없어 확인 못 했다.
- **참고**: 비공개 Git 서브모듈에 `*.env`를 넣어 숨기는 방식은 한 번 커밋되면 Git 기록에 남고 클론할 때 충돌이 나서 비추천이다. 장비용 비밀값은 위 표대로 Vaultwarden에 둔다([SECURITY.md](../../SECURITY.md)).

### 4. Branch Protection / Rulesets (브랜치 보호 잠금)

- **쉬운 말**: `main` 같은 중요한 브랜치를 실수로 덮어쓰기·삭제·강제 푸시하지 못하게 잠그고, 정해 둔 자동 검사를 통과한 코드만 넣게 하는 기능. 오래된 방식이 Branch protection, 새 화면이 Rulesets다.
- **우리 저장소**: `main` 보호 규칙이 켜져 있고(협업자에게 적용) 필수 상태 검사 8개가 걸려 있다. Rulesets 목록은 0개라 기존 Branch protection 방식을 쓴다. 관리자 예외·force push 허용 여부는 조회 권한 밖이라 화면 확인이 필요하고, 남은 점검 항목은 [관리자 체크리스트](../admin-checklist.md) §1에 있다.

### 5. GitHub CLI (`gh`)

- **쉬운 말**: 터미널에서 이슈·PR·자동 검사 결과를 보고 만들 수 있는 공식 명령줄 도구. 예: `gh run list`, `gh pr create`.
- **우리 저장소**: 사용 중. 필수 도구 목록([runtime-requirements.md](runtime-requirements.md))에 있고, `dependabot-auto-merge.yml`이 CI에서 `gh pr review --approve`·`gh pr merge --auto`를 실행한다. 장비 설치 스크립트는 `devices/desktop/scripts/setup-github-cli.ps1`, 에이전트 안내는 `.agents/skills/gh/SKILL.md`.

### 6. Dependabot / Dependency graph (SBOM)

- **쉬운 말**: Dependabot은 쓰는 부품(Actions·라이브러리)에 보안 구멍이나 새 버전이 나오면 알아서 올려 달라는 PR을 만든다. Dependency graph는 내 코드가 쓰는 외부 부품 목록을 자동으로 그려 주고, 그 목록을 **SBOM**(부품 명세서) 파일로 내려받게 해 준다.
- **우리 저장소**: `.github/dependabot.yml`이 GitHub Actions만 감시한다(주 1회, 새 버전 7일 대기, PR 최대 5개, 커밋 접두사 `ci(deps)`). `dependabot-auto-merge.yml`이 패치·마이너는 자동 승인·자동 머지하고 메이저는 사람 검토로 남긴다. Python·npm 등 다른 생태계는 등록돼 있지 않고, SBOM 파일을 만들어 올리는 워크플로도 없다.

### 7. CodeQL / Secret Scanning / Push Protection (자동 보안 경비원)

- **쉬운 말**: CodeQL은 위험한 코드 패턴을 자동 분석하고, Secret Scanning은 저장소에 실수로 들어간 토큰·키를 찾아내며, Push Protection은 그런 값이 든 푸시를 올리기 전에 막는다.
- **우리 저장소**: CodeQL 워크플로 사용 중(`codeql.yml`, javascript-typescript·actions, `main` 푸시·PR·매주 월요일). 비밀값 스캔은 CI `security` 워크플로의 gitleaks가 맡고, 같은 워크플로에서 Bandit(Python)·agentaudit·zizmor도 돈다. GitHub 자체 Secret scanning·Push protection이 켜져 있는지는 조회 권한 밖이라 미확인이며, [관리자 체크리스트](../admin-checklist.md) §3에 켜는 항목이 있다.

## 2티어 · 자주 찾는 편의 기능

### 8. GitHub Pages

- **쉬운 말**: 저장소 안의 HTML·문서를 무료 인터넷 주소로 바로 띄워 주는 웹 호스팅.
- **우리 저장소**: 사용 중. `main`의 `/docs` 폴더가 원본이고 주소는 <https://s1len7.github.io/silent_sdk/>다. 의존성 관제판 `docs/index.html`과 대시보드 `docs/dashboard.html`이 이 주소로 열린다.

### 9. Gists

- **쉬운 말**: 정식 저장소까지 만들 것 없는 짧은 메모·코드 조각·설정 스니펫을 올려 링크로 공유하는 기능. 공개 또는 secret(공개 목록에 안 뜨는 주소 공유용) 중에 고른다. **secret gist도 링크를 아는 사람은 누구나 열 수 있으니 비밀번호·토큰·키는 절대 올리지 않는다.**
- **우리 저장소**: 공개 Gist 0개(API 확인). secret Gist는 공개 목록에 안 보여 확인 못 했다. 미사용.

### 10. Releases & Tags

- **쉬운 말**: Tags는 커밋에 붙이는 이름표, Releases는 특정 시점 코드를 버전 이름으로 묶어 릴리스 노트와 설치 파일을 함께 보관하는 곳.
- **우리 저장소**: `version-tag.yml`이 `main`에 푸시될 때마다 `vYYYY.MM.DD.HHMM` 형식 태그를 자동으로 찍는다(2027-01-01 기준 875개). GitHub Release는 0개라 미사용이고, 버전 릴리스(`v1.0.0`) 설계와 절차만 [release-notes-automation.md](release-notes-automation.md)와 [관리자 체크리스트](../admin-checklist.md) §7.2에 준비돼 있다.

### 11. Templates (Issue · PR · 저장소 양식)

- **쉬운 말**: 이슈·PR·새 저장소를 만들 때 미리 정한 양식이 자동으로 뜨게 해 두는 기능.
- **우리 저장소**: 이슈 템플릿 사용 중(`.github/ISSUE_TEMPLATE/bug_report.yml`·`feature_request.yml`). PR 템플릿 파일은 없고, 이 저장소는 템플릿 저장소(`is_template: false`)도 아니다.

### 12. GitHub Apps / Webhooks (외부 비서·알림 연결)

- **쉬운 말**: GitHub Apps는 외부 서비스에 필요한 권한만 골라 저장소와 연결하는 방식, Webhooks는 푸시·이슈 같은 일이 생길 때 정해진 주소로 실시간 신호를 보내는 기능.
- **우리 저장소**: 이 저장소의 자동 작업 권한은 GitHub App `pickle-com` 설치로 받는다([관리자 체크리스트](../admin-checklist.md) 기준). 전용 봇 `silent-sdk-bot` App은 등록 전 계획 단계다([config/bots.md](../../config/bots.md)). 푸시 알림을 로컬로 넘기는 `github-push-webhook` Cloudflare Worker 뼈대가 `devices/cloudflare-worker/projects/github-push-webhook/`에 있고, 저장소 Webhook 등록·배포 여부는 조회 권한 밖이라 미확인이다.

### 13. Fine-grained PAT / Deploy Keys (좁은 권한 열쇠)

- **쉬운 말**: 저장소 1개·기능 몇 개만 골라 주는 좁은 범위 접근 열쇠. Fine-grained PAT(Personal Access Token)는 사람 대신 쓰는 토큰, Deploy Key는 저장소 하나에 붙이는 SSH 키다.
- **우리 저장소**: 장비·에이전트는 `gh auth login`으로 GitHub CLI에 로그인해 쓴다([runtime-requirements.md](runtime-requirements.md)). 등록된 Deploy Key 목록은 조회 권한이 없어 확인 못 했다.

### 14. Environments / Variables (배포 환경별 설정·승인)

- **쉬운 말**: Environments는 테스트용·실제용 배포 설정을 나누고 실제 배포 전에 수동 승인 버튼을 걸어 두는 기능. Variables는 비밀이 아닌 설정값(주소·버전 등)을 저장소 화면에서 관리하는 기능.
- **우리 저장소**: 직접 만든 배포 Environment는 없다. API에 보이는 `github-pages` 하나는 GitHub Pages가 자동으로 만든 것이다(`main`만 배포 허용). 워크플로가 `vars.*`를 쓰지 않아 Variables는 미사용이다.

### 15. `.` 키 웹 에디터 (`github.dev`)

- **쉬운 말**: 저장소 화면에서 키보드 `.`만 누르면 VS Code와 비슷한 가벼운 웹 편집기로 열려서, 내려받지 않고도 파일을 고치고 커밋할 수 있다.
- **우리 저장소**: 설정할 것이 없는 기본 기능이라 어느 저장소에서나 쓸 수 있다. 사용 기록은 확인 못 했다.

### 16. GitHub Mobile

- **쉬운 말**: 휴대폰 앱에서 알림을 확인하고, PR을 승인하거나 간단한 수정을 하는 기능.
- **우리 저장소**: 개인 휴대폰에 설치했는지·쓰는지는 확인할 수 없다.

### 17. Watch / Notifications

- **쉬운 말**: 저장소 오른쪽 위 Watch 메뉴에서 릴리스·이슈·PR·전체 활동 알림을 받을지 고른다. 계정 알림은 Notification 설정에서 정리한다.
- **우리 저장소**: 저장소에 저장되는 설정이 아니라 사람마다 다른 개인 설정이라 사용 여부는 확인할 수 없다.

## 3티어 · 필요할 때 쓰는 협업·확장 기능

### 18. CODEOWNERS

- **쉬운 말**: 정해 둔 폴더·파일이 바뀐 PR이 열리면 그 담당자를 리뷰어로 자동 지정하는 기능.
- **우리 저장소**: 사용 중. `.github/CODEOWNERS`가 `/AGENTS.md`·`/SECURITY.md`·`/.githooks/`·`/.github/` 변경 시 `@s1len7`를 지정한다.

### 19. Organizations & Teams

- **쉬운 말**: 여러 저장소와 여러 사람의 권한을 조직·팀 단위로 묶어 관리하는 기능.
- **우리 저장소**: 개인 계정(`@s1len7`) 소유 저장소라 미사용이다.

### 20. Profile README

- **쉬운 말**: 내 GitHub 아이디와 같은 이름의 저장소(예: `s1len7/s1len7`)에 `README.md`를 올리면 내 프로필 첫 화면에 그것이 보인다.
- **우리 저장소**: `s1len7/s1len7` 저장소와 `README.md`가 있어 프로필 첫 화면에서 사용 중인 것을 확인했다.

### 21. Insights / Traffic

- **쉬운 말**: 저장소 화면의 Insights에서 기여자·커밋 활동·방문자 수 같은 통계를 본다.
- **우리 저장소**: 메뉴는 기본 제공이고, 방문 통계(Traffic)는 저장소 소유자만 볼 수 있어 조회 권한 밖이라 미확인이다.

### 22. Pin repositories / Pin issues

- **쉬운 말**: 프로필 첫 화면 맨 위에 내가 고른 저장소를 고정(Pin)하고, 이슈 맨 위에 중요한 이슈를 고정해 둔다.
- **우리 저장소**: 프로필 설정이라 저장소 API로 확인되지 않는다(미확인).

### 23. Discussions / Projects / Wiki

- **쉬운 말**: Discussions는 긴 질문·아이디어 게시판, Projects는 할 일 카드 보드(칸반), Wiki는 저장소 옆에 따로 두는 설명서 공간이다.
- **우리 저장소**: Discussions는 꺼짐. Wiki는 기능만 켜져 있고 페이지 0장이며 끄기로 결정했다. Projects는 기능이 켜져 있지만 보드 0개로 아직 미사용이다(도입 계획은 [관리자 체크리스트](../admin-checklist.md) §7.1).

### 24. Codespaces

- **쉬운 말**: 브라우저에서 바로 쓰는 클라우드 작업 환경. 내 컴퓨터에 설치하지 않고 코드를 고치고 실행한다. 무료 사용 시간 한도가 있다.
- **우리 저장소**: 미사용. `.devcontainer` 설정 파일이 없다.

### 25. GitHub Marketplace

- **쉬운 말**: 남이 만든 Actions·앱을 골라 내 저장소에 바로 붙이는 상점.
- **우리 저장소**: 사용 중. 워크플로가 GitHub 공식 `actions/*`·`codeql-action` 외에 `gitleaks-action`(비밀값 검사), `lychee-action`(링크 검사), `zizmor-action`(워크플로 보안 감사), `agentaudit`(에이전트 설정 감사), `dependabot/fetch-metadata`를 가져다 쓴다.

### 26. Repository Archive / Template

- **쉬운 말**: Archive는 더 이상 쓰지 않는 저장소를 읽기 전용으로 얼려 두는 것. Template 저장소는 새 저장소를 만들 때 복제해서 시작하는 원본으로 고정하는 것이다.
- **우리 저장소**: 둘 다 미사용. 이 저장소는 얼려 있지 않고(`archived: false`) 템플릿 저장소도 아니다(`is_template: false`). 이슈·PR 양식은 위 11번 Templates 참고.

### 27. Security Advisories (`SECURITY.md`)

- **쉬운 말**: 보안 문제를 공개 이슈 대신 비공개 창구로 제보받고 정리하는 기능.
- **우리 저장소**: 사용 중. [SECURITY.md](../../SECURITY.md)가 취약점을 저장소 화면의 Security → Report a vulnerability로 제보하라고 안내한다. GitHub의 비공개 제보 설정이 켜져 있는지는 조회 권한 밖이라 미확인이다.

### 28. Packages (`ghcr.io`)

- **쉬운 말**: 도커 이미지·라이브러리 같은 패키지를 저장소에 붙여 배포·보관하는 창고. GitHub Container Registry 주소가 `ghcr.io`다.
- **우리 저장소**: 우리 이미지를 올리는 워크플로는 없어 미사용이다. 대신 장비의 compose 서비스 여러 개가 `ghcr.io`에 있는 공식 이미지를 받아 쓴다([container-images-oss.md](container-images-oss.md)).

### 29. Git LFS

- **쉬운 말**: 영상·큰 이미지처럼 큰 파일을 저장소 본체 밖에 따로 보관하고, 저장소에는 작은 안내 파일만 두는 기능.
- **우리 저장소**: 미사용. `.gitattributes`에 LFS 설정이 없다.

### 30. Copilot

- **쉬운 말**: AI가 코드·설명을 도와주는 GitHub의 코딩 보조 서비스. 터미널에서는 Copilot CLI로도 쓰고, 계정 구독이 필요하다.
- **우리 저장소**: `devices/generic-windows/scripts/setup-copilot-cli.ps1`이 GitHub Copilot CLI 설치를 지원한다. 실제 구독·로그인 사용 여부는 확인 못 했다.

### 31. GitHub Models

- **쉬운 말**: GitHub 계정과 토큰으로 여러 AI 모델을 시험해 보는 기능. 무료 한도 안에서 체험하고 비교할 수 있다.
- **우리 저장소**: 미사용. 저장소에 언급이나 관련 워크플로가 없다.

### 32. Sponsors

- **쉬운 말**: 오픈소스 개발자·프로젝트에 후원 버튼을 붙이고 후원을 받는 기능.
- **우리 저장소**: 미사용. `.github/FUNDING.yml` 파일이 없다.

## 참고 · 갱신 메모

- 이 문서는 사람(`silent`님·지시자)이 나중에 다시 꺼내 보는 메모다. 새 GitHub 기능을 알게 되면 해당 티어에 항목을 한 줄씩 추가하고, 우리 저장소 사용 여부는 저장소 파일과 GitHub API로 확인한 사실만 적는다.
- 조회 권한이 없어 미확인으로 적은 항목은 저장소 소유자 계정 화면에서 확인한다.
