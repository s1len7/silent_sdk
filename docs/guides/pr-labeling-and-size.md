# PR 크기·영역 자동 라벨 설계

`silent_sdk` 풀 리퀘스트에 **크기**(`size/*`)와 **영역**(`area/*`) 라벨을 자동으로 붙이는 설계다. 설정은 복사해 넣을 조각 두 개(`.github/labeler.yml` + 선택 워크플로 하나)로 끝나고, 이 문서는 워크플로 파일을 직접 만들지 않는다. GitHub App 권한에 `workflows`가 없어 `.github/workflows/*.yml`은 사람이 반영한다.

기준일: 2027-01-01 (`main` @ `8a6b484`).

## 1. 현재 상태

| 항목 | 현재 |
| --- | --- |
| 자동 라벨 | [silent-sdk-bot.yml](../../.github/workflows/silent-sdk-bot.yml)이 PR·이슈가 **열릴 때 한 번** `triage`만 붙인다 |
| 수동 라벨 | `enhancement`·`bug`·`documentation`·`ci`·`security`·`dependencies`·`github_actions`·`automation` 등은 저장소에 있지만 수동으로만 붙는다 |
| `.github/labeler.yml` | 없음 |
| 크기·영역 라벨 | 없음 |

## 2. 크기 라벨 (`size/*`)

**변경 줄 수**는 PR의 파일 목록 API(`pulls.listFiles`)에서 받은 파일별 `additions + deletions`의 합이다. 아래 제외 파일은 합계에서 뺀다.

| 라벨 | 변경 줄 수 (제외 파일 제외) |
| --- | --- |
| `size/XS` | 0–10 |
| `size/S` | 11–50 |
| `size/M` | 51–200 |
| `size/L` | 201–500 |
| `size/XL` | 501 이상 |

제외 패턴(한 곳에서만 고치도록 워크플로 스크립트 상단 배열에 둔다):

- lockfile: `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `Cargo.lock`, `poetry.lock`, `uv.lock`, `composer.lock`, `Gemfile.lock`
- 생성 문서: 저장소 루트 `llms.txt` (`tools/gen-llms-txt/gen_llms_txt.py`가 생성)

동작 규칙:

- `opened`·`synchronize`·`reopened`·`ready_for_review`마다 다시 계산하고, 이전 `size/*` 라벨은 지우고 새 크기 라벨 하나만 남긴다. `triage`·`area/*` 등 다른 라벨은 건드리지 않는다.
- 파일 목록 API는 PR당 최대 3000개 파일까지만 돌려준다. 그 상한에 걸린 큰 PR은 사실상 `size/XL`이다.

## 3. 영역 라벨 (`area/*`)

실제 저장소 경로 기준으로 나눈다. 한 PR이 여러 영역을 건드리면 해당 `area/*`가 모두 붙는다.

| 라벨 | 경로 |
| --- | --- |
| `area/silent-hub` | `tools/silent-hub/**` |
| `area/devices` | `devices/**` |
| `area/tools` | `tools/**` 중 `tools/silent-hub/**` 제외 |
| `area/agents` | `.agents/**`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `SOUL.md`, `IDENTITY.md` |
| `area/docs` | `docs/**`, `README.md`, `CONTRIBUTING.md`, `SECURITY.md`, `TODO.md`, `TODO-archive.md`, `llms.txt` |
| `area/config` | `config/**`, `assets/**`, `.env.example`, `.gitignore`, `.gitattributes`, `.coderabbit.yaml`, `.vscode/**`, `skills-lock.json` |
| `area/ci` | `.github/**`, `.githooks/**`, `tests/**` |

어느 패턴에도 없는 경로(예: `logs/` 하위)는 영역 라벨을 받지 않는다.

## 4. `.github/labeler.yml` (복사용)

`actions/labeler` v5 이상 문법이다. 파일을 새로 만들고 아래를 그대로 붙여 넣는다.

```yaml
# .github/labeler.yml — PR이 건드린 경로로 영역 라벨을 붙인다.
area/silent-hub:
  - changed-files:
      - any-glob-to-any-file: 'tools/silent-hub/**'

area/devices:
  - changed-files:
      - any-glob-to-any-file: 'devices/**'

area/tools:
  - all:
      - changed-files:
          - any-glob-to-any-file: 'tools/**'
          - all-globs-to-all-files: '!tools/silent-hub/**'

area/agents:
  - changed-files:
      - any-glob-to-any-file:
          - '.agents/**'
          - 'AGENTS.md'
          - 'CLAUDE.md'
          - 'GEMINI.md'
          - 'SOUL.md'
          - 'IDENTITY.md'

area/docs:
  - changed-files:
      - any-glob-to-any-file:
          - 'docs/**'
          - 'README.md'
          - 'CONTRIBUTING.md'
          - 'SECURITY.md'
          - 'TODO.md'
          - 'TODO-archive.md'
          - 'llms.txt'

area/config:
  - changed-files:
      - any-glob-to-any-file:
          - 'config/**'
          - 'assets/**'
          - '.env.example'
          - '.gitignore'
          - '.gitattributes'
          - '.coderabbit.yaml'
          - '.vscode/**'
          - 'skills-lock.json'

area/ci:
  - changed-files:
      - any-glob-to-any-file:
          - '.github/**'
          - '.githooks/**'
          - 'tests/**'
```

참고: `area/tools`의 `all-globs-to-all-files: '!tools/silent-hub/**'`는 "바뀐 파일 전부가 `tools/silent-hub/**` 밖"일 때만 참이다. 그래서 `tools/silent-hub/`와 다른 `tools/` 폴더를 함께 고친 PR은 `area/silent-hub`만 받는다.

## 5. (선택) `.github/workflows/pr-label.yml` (복사용)

영역 라벨(`actions/labeler`)과 크기 라벨(`actions/github-script`)을 한 워크플로에서 붙인다. 이 저장소는 모든 action을 전체 커밋 SHA로 고정하므로([zizmor.yml](../../.github/zizmor.yml) 규칙) 아래도 SHA로 고정했다. `workflows` 권한이 있는 사람이 파일을 새로 만들어 붙여 넣는다.

```yaml
# .github/workflows/pr-label.yml
name: pr-label

on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]

permissions:
  contents: read
  pull-requests: write

concurrency:
  group: pr-label-${{ github.event.pull_request.number }}
  cancel-in-progress: true

jobs:
  area:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/labeler@bf12e9b00b37c5c0ca2b87b79b2daf7891dbda13 # v7.0.0
        with:
          sync-labels: true

  size:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/github-script@f28e40c7f34bde8b3046d885e986cb6290c5673b # v7
        with:
          script: |
            const sizeLabels = ['size/XS', 'size/S', 'size/M', 'size/L', 'size/XL'];
            const excluded = [
              /(^|\/)(package-lock\.json|pnpm-lock\.yaml|yarn\.lock|Cargo\.lock|poetry\.lock|uv\.lock|composer\.lock|Gemfile\.lock)$/,
              /^llms\.txt$/,
            ];
            const { owner, repo } = context.repo;
            const issue_number = context.issue.number;
            const files = await github.paginate(github.rest.pulls.listFiles, {
              owner,
              repo,
              pull_number: issue_number,
              per_page: 100,
            });
            let lines = 0;
            for (const f of files) {
              if (excluded.some((re) => re.test(f.filename))) continue;
              lines += f.additions + f.deletions;
            }
            const label =
              lines <= 10 ? 'size/XS' :
              lines <= 50 ? 'size/S' :
              lines <= 200 ? 'size/M' :
              lines <= 500 ? 'size/L' : 'size/XL';
            const current = context.payload.pull_request.labels.map((l) => l.name);
            for (const name of sizeLabels) {
              if (name !== label && current.includes(name)) {
                await github.rest.issues.removeLabel({ owner, repo, issue_number, name });
              }
            }
            await github.rest.issues.addLabels({ owner, repo, issue_number, labels: [label] });
            core.info(`${lines} changed lines (lockfiles and llms.txt excluded) -> ${label}`);
```

- `sync-labels: true`는 더 이상 맞지 않는 `area/*`만 떼고 `size/*`·`triage`는 그대로 둔다.
- 포크 PR은 `GITHUB_TOKEN`이 읽기 전용이라 라벨 부착이 실패한다. 이 저장소는 `.github/INDEX.md` 규칙대로 같은 저장소 브랜치(`<GitHub 아이디>/<기능>`)에서 작업하므로 해당되지 않는다.
- `pull_request_target`가 아니라 `pull_request`를 쓰므로 포크 코드에 쓰기 권한이 넘어가지 않는다.

## 6. 라벨 만들기 (한 번)

```bash
R=s1len7/silent_sdk
gh label create size/XS -R "$R" --color 0e8a16 --description "0–10 changed lines (lockfiles and generated llms.txt excluded)"
gh label create size/S  -R "$R" --color 0e8a16 --description "11–50 changed lines"
gh label create size/M  -R "$R" --color fbca04 --description "51–200 changed lines"
gh label create size/L  -R "$R" --color d93f0b --description "201–500 changed lines"
gh label create size/XL -R "$R" --color b60205 --description "501+ changed lines"
gh label create area/silent-hub -R "$R" --color 1d76db --description "tools/silent-hub: Silent Hub, agent bridge, control UI"
gh label create area/devices  -R "$R" --color 1d76db --description "devices/**: device setup and modules"
gh label create area/tools    -R "$R" --color 1d76db --description "tools/** except tools/silent-hub"
gh label create area/agents   -R "$R" --color 1d76db --description "Agent rules, skills, and workspace instructions"
gh label create area/docs     -R "$R" --color 1d76db --description "docs/**, root guides, TODO, generated llms.txt"
gh label create area/config   -R "$R" --color 1d76db --description "config/**, assets/**, repo dotfiles"
gh label create area/ci       -R "$R" --color 1d76db --description "GitHub workflows, hooks, and tests"
```

## 7. 반영·검증 체크리스트

- [ ] §6의 라벨 12개 생성 (`gh label list -R s1len7/silent_sdk`로 확인)
- [ ] `.github/labeler.yml` 추가(에이전트 PR로 가능)
- [ ] `.github/workflows/pr-label.yml` 추가(`workflows` 권한 있는 사람이 직접)
- [ ] `devices/` 파일만 고친 PR을 열어 `area/devices`·`size/*`가 붙고 `triage`가 유지되는지 확인
- [ ] 같은 PR에 커밋을 하나 더 푸시해 이전 `size/*`가 떼지고 새 라벨 하나만 남는지 확인
- [ ] lockfile만 고친 PR이 `size/XS`(다른 변경 파일이 없으면 0줄)로 계산되는지 확인
- [ ] `llms.txt`만 고친 PR이 크기 합계에서 빠지는지 확인
