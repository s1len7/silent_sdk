# 관리자 체크리스트 (`@s1len7`)

협업자·GitHub App(`pickle-com`) 권한으로는 바꿀 수 없는 항목만 모은 목록이다. 모두 저장소 소유자 `@s1len7` 계정(웹 또는 본인 장비)에서 처리한다. 확인 시점: 2027-01-01, `main` `a27f3be2`.

## 1. `main` 브랜치 보호 — Settings → Branches

현재(2027-01-01 확인): 보호 규칙은 켜져 있고 `enforcement_level: non_admins`, 필수 상태 검사 8개가 걸려 있다. 즉 협업자에게만 적용되고 관리자 푸시는 통과한다(`Bypassed rule violations … 8 of 8 required status checks are expected.`). force push·삭제 허용·관리자 예외 같은 세부 토글은 협업자 토큰으로 조회되지 않으니 화면에서 직접 확인한다.

- [ ] **Allow force pushes** 체크 해제 — 2027-01-01 `tui-web-*.png` 히스토리 정리 강제 푸시 뒤 재비활성화 여부 미확인. **Allow deletions**도 해제 유지.
- [ ] **Do not allow bypassing the above settings** 체크(권장) — 관리자도 검사를 통과한 뒤에만 머지되게 한다.
- [ ] 필수 상태 검사에 빠진 두 개 추가 — `Workflow syntax check (actionlint)`는 지금 추가, `Workflow security audit (zizmor)`는 아래 2.1 SHA 고정 뒤 추가. 지금 필수 8개는 `static-checks`·`security` 두 워크플로 job 10개 중 actionlint·zizmor만 빠진 상태다:
  - `bash syntax, line endings, ShellCheck`
  - `PSScriptAnalyzer`
  - `docker compose config`
  - `broken text and headless check`
  - `Python unit tests`
  - `Secret scan (gitleaks)`
  - `Bandit (high severity and confidence)`
  - `Agent config audit (agentaudit)`
- [ ] (선택) **Require a pull request before merging** — 직접 푸시까지 막으려면 켠다.

## 2. 워크플로 수정 (`workflows` 권한 필요)

`.github/workflows/*.yml`은 GitHub App에 Workflows 권한이 없어 협업자가 커밋할 수 없다. GitHub 웹 편집(예: [static-checks.yml 편집](https://github.com/s1len7/silent_sdk/edit/main/.github/workflows/static-checks.yml))이나 본인 계정으로 수정한다.

### 2.1 (필수) `silent-sdk-bot.yml:18` `actions/github-script@v7` SHA 고정 — `security`/`zizmor`가 `main`과 모든 PR에서 실패 중

- 원인: `error[unpinned-uses]: unpinned action reference` — `.github/workflows/silent-sdk-bot.yml:18` (실패 실행: `main` `a27f3be2`의 `security` run `53133460719`). [`.github/zizmor.yml`](../.github/zizmor.yml)의 `unpinned-uses.ignore`에 이 파일만 빠져 있다.
- 고치기: 18행을 아래로 바꾼다(`v7` 태그가 가리키는 커밋 = `v7.1.0`, 2027-01-01 `git ls-remote` 확인).

```diff
-      - uses: actions/github-script@v7
+      - uses: actions/github-script@f28e40c7f34bde8b3046d885e986cb6290c5673b # v7.1.0
```

- 대안(임시): `.github/zizmor.yml`의 `ignore:`에 `silent-sdk-bot.yml`을 추가하면 바로 통과하지만, 파일 주석대로 SHA 고정이 원래 방향이다.
- 처리 뒤 1번에서 `Workflow security audit (zizmor)`를 필수 검사로 추가한다. 그 전에는 zizmor가 필수가 아니라서 PR 머지를 막지는 않는다.

### 2.2 (필수) `static-checks.yml` Python unit tests에 `tools/silent-hub/tests` 추가

이 폴더가 순회 목록에서 빠져 실패 테스트 21건이 CI 밖에 있었다. 2027-01-01 현재 `python3 -m unittest discover -s tools/silent-hub/tests`는 696 tests OK(skipped 2)다. `static-checks.yml` 194~195행 사이에 1줄을 넣는다. 이 job은 필수 검사이므로 직접 `main`에 커밋하지 말고 PR로 넣어 `Python unit tests` 통과를 확인한 뒤 머지한다.

```diff
             tools/silent-hub/control-chat-ui/tests \
+            tools/silent-hub/tests \
             tools/cron-watch/tests \
```

### 2.3 (선택) 중복 실행 취소·JS 문법 검사

- `static-checks.yml`에는 이미 `concurrency: cancel-in-progress: true`(10~12행)가 있다. 나머지 워크플로(`security.yml`·`silent-sdk-bot.yml`·`version-tag.yml`·`dependabot-auto-merge.yml`)에는 없으니 `security.yml`에 추가하면 연속 푸시 때 앞선 실행을 취소해 준다.

```yaml
concurrency:
  group: security-${{ github.ref }}
  cancel-in-progress: true
```

- `node --check` 단계는 아직 없다. 추적 중인 `*.js`/`*.mjs` 38개(`tools/silent-hub/web/page_*.js`, `devices/cloudflare-worker/projects/*/*.js` 등)를 검사하려면 `static-checks.yml` job에 아래 단계를 추가한다(작성 환경에 node가 없어 미검증 — PR CI에서 확인).

```yaml
      - name: node --check for tracked JS
        run: |
          fail=0
          while IFS= read -r -d '' f; do
            node --check "$f" || { echo "::error file=${f}::node --check failed"; fail=1; }
          done < <(git ls-files -z -- '*.js' '*.mjs' ':(exclude)*/upstream/*')
          exit "$fail"
```

## 3. Security & Quality 탭 — Settings → Code security

현재 토글 상태는 협업자 토큰으로 조회되지 않는다(`security_and_analysis` 비노출).

- [ ] **Secret scanning** + **Push protection** — gitleaks는 푸시 뒤 CI에서 잡지만, Push protection은 토큰·키가 든 푸시 자체를 막는다.
- [ ] **Private vulnerability reporting** — [SECURITY.md](../SECURITY.md)가 제보 경로로 "Security → Report a vulnerability"를 안내하므로 함께 켠다.
- [ ] **CodeQL Code Scanning**(default setup) — Bandit은 Python(`tools/`)만 본다. JS·Actions·스크립트 사각지대를 보완한다.
- **Discussions — 끄기 확정**(2027-01-01 확인: `has_discussions: false`). 질문·건의는 Issues로 충분하므로 켜지 않는다. 결정 근거는 §7.3.

## 4. Community Standards — Insights → Community Standards

현재 없음(2027-01-01 확인): `LICENSE`, `CODE_OF_CONDUCT.md`. README·SECURITY·이슈/PR 템플릿은 있고 `CONTRIBUTING.md`는 PR #35로 들어온다.

- [ ] **LICENSE** — 지금은 라이선스가 없어(`license: null`) 공개 저장소여도 법적으로는 재사용 불가(All rights reserved)다. 셋 중 하나를 고른다:
  - **MIT** — 짧고 재사용이 자유롭다. 저작권·허가 문구만 유지하면 된다.
  - **Apache-2.0** — MIT에 특허 허여·상표 조항을 더한다. 특허를 의식하면 이쪽.
  - **라이선스 없음(유지)** — 외부인이 재사용할 수 없다. 코드 공유가 목적이면 위 둘 중 하나가 낫다.
- [ ] **CODE_OF_CONDUCT.md** — Contributor Covenant v2.1 같은 표준 본문을 넣는다. 연락처는 개인 이메일 대신 저장소 공개 채널(GitHub Security Advisories 또는 이슈)로 적는다.

## 5. 본인 장비·계정에서만 확인 가능

### 5.1 Windows 실기 확인 (Linux CI로 검증 불가)

- [ ] `tray-status.ps1` + `core_service.py`: 정지 플래그 경로 통일(PR #18, `891d7996`) — 트레이에서 정지·재시작을 1회 실행해 정지 플래그가 정상 동작하는지 확인.
- [ ] `devices/desktop/scripts/setup-sandbox.ps1` (`10b7db0e`): 1회 실행해 `install-steps.log`가 실행마다 새로 시작되는지, `VisualEffects` 키가 없는 프로필에서 `THEME failed`가 거짓 기록되지 않는지 확인.
- [ ] M11 파일 조작 키 `F2`(이름 변경)·`F5`(복사)·`F6`(이동)·`F7`(폴더)·`F8`(삭제 확인 모달) — TUI는 Windows 터미널, 웹은 브라우저에서 확인. 삭제가 `y` 확인 뒤에만 실행되는지 포함.
- [ ] `.agents/` → `docs/agent/` 이행 뒤 `.claude/` 정션 점검 (Windows 실기) — `devices/desktop/scripts/lib-agent-rules.ps1`이 `.claude/skills` → `.agents/skills`, `.claude/{rules,agents,output-styles}` → `docs/agent/*` 정션을 다시 만들고, 옛 `.claude/commands`·에이전트 홈 `commands` 정션이 끊어진 채 남으면 제거한다. 옛 `.agents/{rules,commands,agents}`를 가리키던 정션이 끊어진 정션(dangling junction)으로 남지 않는지 setup을 다시 돌려 확인한다(배경: [agent-workspace-structure.md](architecture/agent-workspace-structure.md)).

### 5.2 `SILENT_INBOX_TOKEN` 회전

- [ ] 인박스 서버(NAS `silent-inbox/log-token.txt`)의 쓰기 전용 토큰을 새 값으로 바꾼다. 옛 값은 `devices/` 하드코딩 제거 때 폐기 대상이었고 git 히스토리에 남아 있다(`c5eef833`, `55648f15`, `e29f23d4`).
- [ ] 서버를 재시작해야 새 토큰이 적용된다 — `server.py`는 시작할 때만 `log-token.txt`를 읽는다. 절차는 [silent-inbox README](../devices/ds218plus/projects/silent-inbox/README.md)의 배포 절을 따른다: `ssh silent-nas.local 'pkill -f "[p]ython3 server.py"; sleep 6; curl -s http://127.0.0.1:6874/healthz'` (`[p]` 대괄호 패턴은 원격 셸 자신이 `pkill`에 함께 걸리지 않게 하고, `run.sh` 감시 루프가 5초 뒤 다시 띄운다. README 81행의 같은 명령도 대괄호 패턴으로 바꾸는 게 안전하다).
- [ ] 각 장비에 새 값을 넣는다. 아래 스크립트들은 Bitwarden을 읽지 않고 **환경변수 또는 상위 폴더의 `.env`**(스크립트 위치에서 위로 올라가며 탐색)만 읽으며, 환경변수에 옛 값이 있으면 그 값이 우선한다. 사용처: `devices/_shared/setup_log_shipper.sh`, `devices/generic-windows/scripts/setup-log-shipper.ps1`, `devices/generic-windows/scripts/setup-debug-inbox.ps1`. [`.env.example`](../.env.example)에는 `SILENT_INBOX_URL`만 있고 토큰 항목이 없다(빈 `# SILENT_INBOX_TOKEN=` 추가는 코드 PR로 가능).
- [ ] 새 토큰으로 셋업 로그 번들 1건이 전송되는지, 옛 토큰은 거부되는지 확인한다.

## 6. 문서 색인 (`llms.txt`)

- `llms.txt`는 `.agents/skills/`, `docs/agent/rules/`, `docs/architecture/`, `docs/guides/`, `tools/*/README.md`를 담고, 사람 전용 문서(`docs/README.md`·`docs/admin-checklist.md` 등)는 담지 않는다. 이 문서를 추가해도 재생성은 필요 없다.
- 위 폴더의 규칙·스킬·문서를 바꾼 뒤에는 `python3 tools/gen-llms-txt/gen_llms_txt.py`로 재생성하고 `sh .githooks/check-llms-txt.sh`로 확인한다.

## 7. GitHub 기능 결정 — Projects · Releases · Wiki · Discussions

2027-01-01 확정 사항이다. 현재 상태는 같은 날 `main` `ac974f39` 기준으로 GitHub API(`repos/s1len7/silent_sdk`)·`gh`·`git ls-remote`에서 확인했다: `has_wiki: true`, `has_discussions: false`, `has_projects: true`, 저장소 Projects v2 0개, GitHub Release 0개, timestamp 태그 875개.

### 7.1 GitHub Projects — 보드 1개 도입 (소유자 `s1len7`가 UI에서 생성)

사용자 소유 Projects v2 보드는 협업자 토큰으로 만들 수 없어 `@s1len7` 계정 화면에서 한다.

- [ ] **보드 1개 생성** — 저장소 → Projects → New project → **Board**. 이름 예: `silent_sdk roadmap`.
- [ ] **Status 필드 열 4개 구성** — 기본 `Todo`·`In Progress`·`Done`에 `Review`를 추가하고 이름·순서를 아래대로 맞춘다.

| 순서 | 열 이름 | 의미 |
| --- | --- | --- |
| 1 | `Backlog (대기)` | 아직 착수하지 않은 이슈·PR |
| 2 | `In Progress (진행)` | 작업 중 |
| 3 | `Review (리뷰)` | PR 리뷰·CI 확인 중 |
| 4 | `Done (완료)` | 머지·종료 |

- [ ] **자동 추가 규칙** — 프로젝트 → Settings → Workflows → **Auto-add to project**를 켜고 필터에 `is:open repo:s1len7/silent_sdk`를 넣는다. 화면이 항목 종류를 요구하면 이슈용 `is:issue is:open repo:s1len7/silent_sdk`와 PR용 `is:pr is:open repo:s1len7/silent_sdk` 두 규칙으로 나눠 넣는다.
- [ ] **뷰 3개 구성** — 아래 뷰를 둔다.
  - `Board`(Board 레이아웃) — Status 기준으로 묶어 위 표의 열 순서 그대로.
  - `By area`(Table 레이아웃) — Label 기준으로 묶기. `area/*` 라벨(예: `area/hub`, `area/devices`, `area/ci`, `area/docs`)이 없으면 그룹이 비어 보이므로 먼저 만든다.
  - `By size`(Table 레이아웃) — Label 기준으로 묶기. `size/*` 라벨(예: `size/S`, `size/M`, `size/L`)을 먼저 만든다.

2027-01-01 현재 저장소 라벨 16개(`accessibility` `bug` `documentation` `duplicate` `enhancement` `good first issue` `help wanted` `invalid` `question` `wontfix` `dependencies` `github_actions` `triage` `automation` `ci` `security`)에는 `area/*`·`size/*`가 없다. 두 Table 뷰를 쓰려면 라벨부터 만든다.

### 7.2 GitHub Releases — 마일스톤 semver 릴리스

설계, 복사용 조각, 운영 절차는 이미 머지된 [릴리스 노트·CHANGELOG 자동화 설계](guides/release-notes-automation.md)(PR #38, `a9ef8efa`)에 있다. 여기에는 관리자가 실제로 할 일만 적는다.

- [ ] `.github/release.yml`을 가이드 §4 그대로 추가 — PR 라벨 기준 릴리스 노트 분류(필수).
- [ ] (선택) `feat` `fix` `docs` `refactor` `test` `chore` 라벨 6개를 만들고 `.github/workflows/pr-label.yml` 추가 — 가이드 §5. 라벨러가 없어도 기존 라벨(`enhancement`·`bug`·`documentation` 등)만으로 분류된다.
- [ ] (선택) `.github/workflows/release.yml` 추가 — 가이드 §6. 새 워크플로의 `actions/checkout`은 SHA로 고정하거나 `.github/zizmor.yml`의 `unpinned-uses.ignore`에 `release.yml`을 넣는다.
- [ ] **첫 마일스톤 릴리스 `v1.0.0`** — 초안으로 만들어 노트를 확인한 뒤 게시한다(가이드 §7):

```bash
gh release create v1.0.0 --target "$(git rev-parse origin/main)" --generate-notes --draft --title "v1.0.0"
gh release edit v1.0.0 --draft=false
```

- [ ] **timestamp 태그 875개는 릴리스로 만들지 않는다** — `version-tag.yml`이 `main` 푸시마다 찍는 `vYYYY.MM.DD.HHMM` 태그는 롤백 지점으로 그대로 두고, GitHub Release는 마일스톤 semver(`vMAJOR.MINOR.PATCH`)에만 만든다(`v2027.01.01.2106` 같은 태그 875개를 전부 릴리스로 만들지 않는다).

### 7.3 GitHub Wiki·Discussions — 끄기 확정

| 기능 | 현재(2027-01-01 확인) | 결정 | 처리 |
| --- | --- | --- | --- |
| Wiki | 기능 켜짐(`has_wiki: true`), 위키 저장소 미초기화(`silent_sdk.wiki.git` not found, 페이지 0장) | **끈다** | Settings → Features → **Wikis** 체크 해제 |
| Discussions | 꺼짐(`has_discussions: false`) | **끈 상태 유지** | 할 일 없음 |

- **Wiki를 끄는 이유**: `docs/`가 이미 문서 자체이자 GitHub Pages 소스([docs/README.md](README.md))이고, 전체 색인 [llms.txt](../llms.txt)가 함께 갱신된다. Wiki는 Pages·`llms.txt`와 따로 노는 두 번째 문서 저장소라 같은 내용이 두 군데로 갈라져 어긋나게 된다. Wiki는 초기화되지 않아 끄면서 잃을 내용도 없다.
- **Discussions를 켜지 않는 이유**: 질문·건의 공간은 Issues로 충분하다. 3번의 Discussions 항목은 이 결정으로 닫혔다.
