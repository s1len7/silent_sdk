# 릴리스 노트·CHANGELOG 자동화 설계

`silent_sdk`는 `main`에 푸시될 때마다 시각 기반 태그(`vYYYY.MM.DD.HHMM`)를 자동으로 찍지만, GitHub Release는 아직 하나도 없다. 이 문서는 그 태그를 그대로 두면서 **마일스톤에만** 사람이 읽는 GitHub Release와 자동 생성 릴리스 노트를 붙이는 설계다. 설정은 복사해 넣을 조각 세 개(`.github/release.yml` + 선택 워크플로 두 개)로 끝나고, 이 문서는 워크플로 파일을 직접 만들지 않는다.

## 1. 현재 상태 (2027-01-01 기준)

| 항목 | 현재 |
| --- | --- |
| 태그 | [version-tag.yml](../../.github/workflows/version-tag.yml)이 `main` 푸시마다 `vYYYY.MM.DD.HHMM`(같은 분에 겹치면 `.SS` 추가) lightweight 태그를 만든다. 첫 태그 `v2026.12.20.1245` 뒤로 875개 |
| GitHub Release | 0개. `.github/release.yml` 없음 |
| 변경 이력 | 커밋·PR 제목의 Conventional Commits 접두사(`feat`, `fix`, `docs`, `chore`, `refactor`, `test`)와 GitHub 비교 링크로만 확인 |
| PR 라벨 | [silent-sdk-bot.yml](../../.github/workflows/silent-sdk-bot.yml)이 모든 PR에 `triage`를 자동으로 붙인다. `enhancement`·`bug`·`documentation`·`ci`·`security`·`dependencies`·`github_actions`·`automation` 라벨은 저장소에 있지만 수동으로만 붙는다 |
| Dependabot | [dependabot.yml](../../.github/dependabot.yml)이 github-actions 업데이트를 주간으로 열고 커밋 접두사는 `ci(deps)`다. 해당 PR에는 `dependencies`·`github_actions` 라벨이 붙는다 |

## 2. 설계 결정: timestamp 태그는 유지, GitHub Release는 마일스톤에만

| 선택지 | 내용 | 판단 |
| --- | --- | --- |
| A. 현행 유지 | timestamp 태그만 | 변경 요약을 사람이 매번 커밋 목록에서 읽어야 한다 |
| B. timestamp 태그 + semver GitHub Release **(권장)** | `version-tag.yml`은 손대지 않고, 마일스톤 커밋에 `vMAJOR.MINOR.PATCH` 릴리스만 만들고 노트는 자동 생성 | 커밋마다 롤백 지점은 그대로이고, 릴리스당 태그가 1개만 늘어난다 |
| C. timestamp 태그를 전부 릴리스로 | `gh release create v2027.01.01.2106`을 875번 | 릴리스 피드가 노이즈로 가득 찬다. `v2027.01.01.2106`은 semver가 아니라 GitHub의 "Latest" 자동 판정(버전 비교)을 기대하기 어렵다 |
| D. release-please 같은 버전 범프 봇 | PR마다 버전 커밋·릴리스 PR 생성 | 커밋마다 이미 태그가 찍히는 저장소라 이득이 작고, 봇 커밋과 워크플로 권한만 늘어난다 |

**semver 기준 제안**

| 올리는 자리 | 기준 | 예 |
| --- | --- | --- |
| MAJOR | 설치 진입점·스크립트 경로·도구 이름이 바뀌어 기존 명령이 깨질 때 | P0 도구 통합처럼 이름·경로가 바뀐 묶음 |
| MINOR | 장비·도구·워크플로 추가처럼 쓰임이 늘 때 | 새 장비 폴더, 새 도구, 새 CI 검사 |
| PATCH | `docs`·`chore`·`refactor`·`test`·`fix`만 있는 묶음 | 문서 정리, 버그 수정 |

첫 릴리스는 `v1.0.0`으로 잡고 이후에는 `vMAJOR.MINOR.PATCH`만 쓴다. timestamp 태그(`v2027.01.01.2106`)와 이름이 겹치지 않는다.

## 3. 만드는 방법 — 조각 세 개

| 조각 | 역할 | 필요 |
| --- | --- | --- |
| `.github/release.yml` | 자동 생성 노트의 분류 규칙(PR 라벨 → 섹션) | 필수. 코드 없음 |
| `.github/workflows/release.yml` | 수동 실행(`workflow_dispatch`) + 월 1회 `gh release create --generate-notes` | 선택 (§6) |
| `.github/workflows/pr-label.yml` | PR 제목의 Conventional Commits 접두사를 라벨로 부착 | 선택 (§5) |

GitHub의 자동 생성 노트는 **PR 라벨**로 분류한다(커밋 제목 접두사를 직접 읽지 않는다). 그래서 `.github/release.yml`은 접두사와 같은 이름의 라벨(`feat`·`fix`·`docs`·`chore`·`refactor`·`test`)을 먼저 찾고, 저장소에 이미 있는 라벨(`enhancement`·`bug`·`documentation` 등)도 같은 섹션에 매핑한다. 라벨러(§5)를 넣지 않아도 기존 라벨만으로 분류되고, 라벨러를 넣으면 Conventional Commits 접두사만으로 자동 분류된다.

## 4. `.github/release.yml` (복사용)

```yaml
# .github/release.yml
changelog:
  exclude:
    labels:
      - duplicate
      - invalid
      - wontfix
      - question
      - ignore-for-release
  categories:
    - title: "✨ Features (feat)"
      labels:
        - feat
        - enhancement
    - title: "🐛 Bug Fixes (fix)"
      labels:
        - fix
        - bug
    - title: "🔒 Security"
      labels:
        - security
    - title: "📝 Docs (docs)"
      labels:
        - docs
        - documentation
    - title: "♻️ Refactor"
      labels:
        - refactor
    - title: "✅ Tests"
      labels:
        - test
    - title: "📦 Dependencies"
      labels:
        - dependencies
    - title: "🔧 Chore & CI"
      labels:
        - chore
        - ci
        - github_actions
        - automation
    - title: "Other Changes"
      labels:
        - "*"
```

읽는 법과 함정:

- `changelog.exclude.labels`에 `triage`를 넣으면 안 된다. 봇이 모든 PR에 붙이므로 모든 PR이 노트에서 빠진다. `triage`만 가진 PR은 마지막 catch-all(`"*"`)로 흘러 `Other Changes`에 남는다.
- 카테고리는 위에서부터 **먼저 맞는 하나에만** 들어가고 거기서 끝난다. 그래서 `dependencies`를 `github_actions`가 들어 있는 `Chore & CI`보다 위에 둔다. Dependabot PR은 두 라벨을 함께 달고 오기 때문이다.
- 마지막 `"*"` catch-all은 필수이고 큰따옴표로 감싼다. 맨 `*`는 YAML 별칭이라 파일이 파싱되지 않는다.
- 라벨이 `triage`뿐인 PR은 `Other Changes`에 모인다. 접두사 라벨러(§5)를 넣거나 기존 라벨을 붙이면 해당 섹션으로 간다.
- 제목의 이모지가 싫으면 `title:` 문자열만 바꾸면 된다.

## 5. (선택) PR 제목 접두사 → 라벨 자동 부착

먼저 접두사와 같은 이름의 라벨 6개를 만든다(이미 있으면 `--force`로 갱신하거나 빼고 실행한다).

```bash
gh label create feat --description "Conventional Commits: feat" --color 1D76DB
gh label create fix --description "Conventional Commits: fix" --color D73A4A
gh label create docs --description "Conventional Commits: docs" --color 0075CA
gh label create refactor --description "Conventional Commits: refactor" --color FBCA04
gh label create test --description "Conventional Commits: test" --color 0E8A16
gh label create chore --description "Conventional Commits: chore" --color 5319E7
```

그다음 `.github/workflows/pr-label.yml`:

```yaml
name: pr-label

on:
  pull_request:
    types: [opened, edited, reopened, ready_for_review]

permissions:
  pull-requests: write

concurrency:
  group: pr-label-${{ github.event.pull_request.number }}
  cancel-in-progress: true

jobs:
  label:
    runs-on: ubuntu-latest
    steps:
      - name: Label by Conventional Commit prefix
        env:
          GH_TOKEN: ${{ github.token }}
          PR: ${{ github.event.pull_request.number }}
        run: |
          set -euo pipefail
          # Re-read the current title so a stale run never applies an outdated prefix
          # (concurrency cancels older runs per PR as well).
          title=$(gh api "repos/$GITHUB_REPOSITORY/pulls/$PR" --jq '.title')
          type=$(printf '%s\n' "$title" | sed -nE 's/^([A-Za-z]+)(\([^)]+\))?!?: .*/\1/p' | head -n 1 | tr '[:upper:]' '[:lower:]')
          case "$type" in
            feat|fix|docs|chore|refactor|test) ;;
            *) type="" ;;
          esac
          current=$(gh api --paginate "repos/$GITHUB_REPOSITORY/issues/$PR/labels" --jq '.[].name')
          for old in feat fix docs chore refactor test; do
            if [ "$old" != "$type" ] && printf '%s\n' "$current" | grep -x "$old" >/dev/null; then
              gh api --method DELETE "repos/$GITHUB_REPOSITORY/issues/$PR/labels/$old" --silent
            fi
          done
          if [ -n "$type" ]; then
            gh api --method POST "repos/$GITHUB_REPOSITORY/issues/$PR/labels" -f "labels[]=$type" --jq '.[].name'
          else
            echo "No Conventional Commit prefix (feat|fix|docs|chore|refactor|test): $title"
          fi
```

- `fix(silent-hub): ...`, `docs(agents)!: ...` 모두 접두사만 뽑아 라벨로 붙인다.
- PR 제목을 고쳐 접두사가 바뀌거나 접두사가 사라지면 이전 접두사 라벨(예: `fix`)을 지우고, 접두사가 있으면 새 라벨만 남긴다. `triage`나 다른 라벨은 건드리지 않는다.
- 같은 PR에 edited 이벤트가 겹쳐도 라벨이 어긋나지 않게 `concurrency`로 PR별 실행을 직렬화(이전 실행 취소)하고, 실행 안에서 PR 제목을 API로 다시 읽어 최신 제목 기준으로 판정한다.
- 같은 저장소 브랜치의 PR에서만 동작한다. 포크 PR에서는 `GITHUB_TOKEN`이 읽기 전용이라 라벨 부착이 실패한다.
- Dependabot PR(`ci(deps): ...`)은 접두사가 목록에 없지만 `dependencies` 라벨을 이미 달고 오므로 §4의 `Dependencies` 섹션으로 간다.

## 6. (선택) 릴리스 워크플로 `.github/workflows/release.yml` (복사용)

`workflow_dispatch`(수동)로 태그를 직접 지정해 릴리스를 만들고, `schedule`(매월 1일 09:00 KST)에는 **게시된** 릴리스 중 semver가 가장 큰 태그(초안 제외) 뒤 커밋을 Conventional Commits 접두사로 판정해 다음 버전을 고른다. `!:`·`BREAKING CHANGE`가 있으면 MAJOR는 사람이 정해야 하므로 자동 릴리스를 건너뛰고, `feat`이 있으면 MINOR를, 그 밖에는 PATCH를 올린다. 예약 실행이 고른 버전은 틀릴 수 있으므로 **초안(draft)으로만** 만들고, 사람이 확인해 게시한다. 게시하지 않은 초안이 남아 있으면 다음 예약 실행은 건너뛴다. 월 자동 릴리스가 싫으면 `schedule:` 블록만 지우면 된다.

```yaml
name: release

on:
  workflow_dispatch:
    inputs:
      tag:
        description: "Release tag in vMAJOR.MINOR.PATCH form. Empty = auto bump from commits since the last published release."
        required: false
        default: ""
      draft:
        description: "Create as draft"
        type: boolean
        default: false
  schedule:
    - cron: "0 0 1 * *" # 매월 1일 09:00 KST (UTC 00:00)

permissions:
  contents: write
  pull-requests: read

concurrency:
  group: release
  cancel-in-progress: false

jobs:
  release:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0

      - name: Decide release tag
        id: decide
        env:
          GH_TOKEN: ${{ github.token }}
          INPUT_TAG: ${{ inputs.tag }}
          INPUT_DRAFT: ${{ inputs.draft }}
        run: |
          set -euo pipefail
          tag="$INPUT_TAG"
          skip=false
          draft="${INPUT_DRAFT:-false}"
          if [ -z "$tag" ]; then
            # No explicit tag (scheduled run): create a draft so the chosen bump can be reviewed first.
            draft=true
            releases=$(gh api --paginate --slurp "repos/$GITHUB_REPOSITORY/releases")
            pending=$(jq '[.[][] | select(.draft)] | length' <<< "$releases")
            last=$(jq -r '[.[][] | select(.draft | not) | .tag_name | select(test("^v[0-9]+\\.[0-9]+\\.[0-9]+$"))] | sort_by(ltrimstr("v") | split(".") | map(tonumber)) | last // empty' <<< "$releases")
            if [ "$pending" -gt 0 ]; then
              echo "A draft release is pending; publish or delete it first."
              skip=true
            elif [ -z "$last" ]; then
              echo "No published release yet. Publish the first one with workflow_dispatch (e.g. v1.0.0)."
              skip=true
            else
              range="$last..HEAD"
              count=$(git rev-list --count "$range")
              if [ "$count" -eq 0 ]; then
                echo "No commits since $last; nothing to release."
                skip=true
              else
                subjects=$(git log --format=%s "$range")
                messages=$(git log --format=%B "$range")
                major=${last#v}; major=${major%%.*}
                rest=${last#v*.}; minor=${rest%%.*}; patch=${rest##*.}
                if grep -iE '^[a-z][a-z-]*(\([^)]+\))?!: ' <<< "$subjects" >/dev/null ||
                  grep -E '^BREAKING[ -]CHANGE: ' <<< "$messages" >/dev/null; then
                  echo "Breaking change since $last; create a MAJOR release manually with workflow_dispatch."
                  skip=true
                elif grep -iE '^feat(\([^)]+\))?: ' <<< "$subjects" >/dev/null; then
                  tag="v${major}.$((minor + 1)).0"
                else
                  tag="v${major}.${minor}.$((patch + 1))"
                fi
              fi
            fi
          fi
          if [ "$skip" = false ] && git rev-parse -q --verify "refs/tags/$tag" >/dev/null; then
            echo "Tag $tag already exists." >&2
            exit 1
          fi
          {
            echo "tag=$tag"
            echo "skip=$skip"
            echo "draft=$draft"
          } >> "$GITHUB_OUTPUT"

      - name: Create GitHub Release
        if: steps.decide.outputs.skip != 'true'
        env:
          GH_TOKEN: ${{ github.token }}
          TAG: ${{ steps.decide.outputs.tag }}
          DRAFT: ${{ steps.decide.outputs.draft }}
        run: |
          args=(--target "$GITHUB_SHA" --generate-notes --title "$TAG")
          if [ "$DRAFT" = "true" ]; then
            args+=(--draft)
          fi
          gh release create "$TAG" "${args[@]}"
```

- 수동 실행(`workflow_dispatch`)은 `tag`를 넣으면 그 태그로 릴리스를 만든다. 마지막 릴리스가 `HEAD`를 가리켜도 건너뛰지 않는다. `draft`를 켜면 초안으로 만들고, `tag`를 비우면 예약 실행과 같은 자동 판정(초안 생성)을 쓴다.
- 자동 판정은 GitHub Releases 전체를 `gh api --paginate --slurp`로 받아 초안을 뺀 `vMAJOR.MINOR.PATCH` 태그 중 **가장 높은 버전**을 기준으로 잡고 `그 태그..HEAD` 커밋을 본다. 미게시 초안이 하나라도 있으면 `skip=true`로 건너뛰므로 초안을 먼저 게시하거나 지운다. 예약·수동 실행이 겹쳐도 초안이 두 번 만들어지지 않게 `concurrency: group: release`(cancel-in-progress: false)로 실행을 직렬화한다. 커밋이 없거나, 제목에 `!:`가 붙은 커밋(`feat!:`·`build-system!:` 등) 또는 본문에 `BREAKING CHANGE:`가 있으면 `skip=true`다. `feat`·`!:` 판정은 커밋 제목(`%s`)만 보고 `BREAKING CHANGE:`만 전체 메시지(`%B`)를 본다. 본문에 예시로 적은 `feat:` 줄은 무시한다. 판정 명령이 실패하면 `set -euo pipefail`로 작업이 실패한다(릴리스가 만들어지지 않는다).
- `--target "$GITHUB_SHA"`는 워크플로를 실행한 커밋에 태그를 고정한다. Run workflow 화면에서 브랜치를 바꾸지 않으면 `main`에서 실행한다.
- `--generate-notes`만 넘기면 직전 릴리스 이후 범위로 노트를 만든다. 첫 릴리스처럼 범위를 직접 정하려면 §7의 `--notes-start-tag`를 쓴다.
- 새 워크플로의 `actions/checkout@v7`은 zizmor `unpinned-uses`에 걸린다. `.github/zizmor.yml`의 `rules.unpinned-uses.ignore`에 `release.yml`을 추가하거나 액션을 전체 SHA로 고정한다. `pr-label.yml`은 액션을 쓰지 않아 해당 없다. (`silent-sdk-bot.yml`의 기존 zizmor 실패는 이 작업과 무관하다.)

## 7. 운영 절차

### GitHub CLI로 바로 내기

```bash
# 지금 origin/main 기준 첫 릴리스 (초안으로 먼저 확인)
git fetch origin
gh release create v1.0.0 --target "$(git rev-parse origin/main)" --generate-notes --draft --title "v1.0.0"

# 노트 범위를 특정 태그 이후로 제한하려면 위 명령 대신 아래를 실행한다 (둘 중 하나만)
gh release create v1.0.0 --target "$(git rev-parse origin/main)" --generate-notes --notes-start-tag v2027.01.01.2058 --draft --title "v1.0.0"

# 초안 확인 후 게시
gh release edit v1.0.0 --draft=false
```

또는 GitHub Actions → `release` → Run workflow에서 태그를 넣고 `draft`를 켠다.

### 예약 실행이 만든 초안 확인

```bash
gh release list                                          # 최근 순, Type 열의 Draft 확인 (초안은 맨 위)
gh release view v1.1.0 --json isDraft,body --jq '.body'   # 버전·노트 확인
```

확인 후 게시한다:

```bash
gh release edit v1.1.0 --draft=false
```

초안을 버릴 때는 위 대신 지운다:

```bash
gh release delete v1.1.0 --yes
# 초안을 지운 뒤 태그가 남아 있으면: git push origin :refs/tags/v1.1.0
```

초안이 남아 있으면 다음 예약 실행이 건너뛰므로, 확인 후 게시하거나 지운다.

### 릴리스 체크리스트

1. 릴리스 지점 정하기 — 보통 마일스톤 PR이 머지된 직후의 `main`
2. 태그 중복 확인 — `git rev-parse -q --verify refs/tags/v1.0.0`가 비어 있어야 정상
3. `--draft`로 만들어 노트 확인 — 카테고리 섹션, `Other Changes`로 밀린 PR, Dependabot·Docs 위치
4. 게시 후 `gh release view v1.0.0`로 본문 확인

## 8. 주의·한계

- 자동 생성 노트는 머지된 PR 목록, 새 기여자, `Full Changelog` 비교 링크로 구성된다. PR을 거치지 않고 `main`에 바로 푸시한 커밋은 목록에 나오지 않고 비교 링크에만 보인다.
- 분류 기준은 커밋 제목이 아니라 PR 라벨이다. 라벨러(§5)를 넣지 않으면 라벨 없는 PR은 `Other Changes`로 간다.
- `version-tag.yml`은 수정하지 않는다. 릴리스가 만드는 semver 태그(`v1.2.3`)와 `version-tag.yml`이 만드는 timestamp 태그는 이름 공간이 겹치지 않는다.
- 워크플로 파일(`.github/workflows/*.yml`)과 `.github/release.yml`은 워크플로 권한을 일반 문서 PR과 분리하기 위해 이 문서 PR에 넣지 않았다. 관리자가 별도 PR로 복사한다.

## 9. 적용 순서 (관리자 체크리스트)

- [ ] `.github/release.yml`을 §4 그대로 추가
- [ ] (선택) `gh label create` 6개 라벨 생성(§5) → `.github/workflows/pr-label.yml` 추가
- [ ] (선택) `.github/workflows/release.yml` 추가 → `.github/zizmor.yml`의 `unpinned-uses.ignore`에 `release.yml` 추가 또는 SHA 고정
- [ ] 첫 릴리스 `v1.0.0`을 `--draft`로 만들어 노트를 확인한 뒤 게시
- [ ] 이후: 마일스톤 때 수동 `workflow_dispatch`(초안 확인 후 게시), 평시에는 월 1회 `schedule`이 초안을 만든다(원치 않으면 `schedule:` 블록 삭제)

## 관련 문서

- [CI/CD 개념 정리 치트시트](cicd-cheatsheet.md)
- [문서 안내](../README.md)
- [.github 안내](../../.github/INDEX.md)
- [version-tag.yml](../../.github/workflows/version-tag.yml)
