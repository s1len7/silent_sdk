# `.silent/memory/` — 저장소 공용 메모리

`silent_sdk`에서 일하는 에이전트가 작업하며 얻은 결정·회고를 남기는 저장소 자체 규약(de-facto, 업계 표준 아님) 폴더다. **정제된 공용 파일만 Git으로 추적**하고, 계속 쌓이는 일지·로컬 캐시는 `.gitignore`로 막아 커밋되지 않는다.

사람이 읽는 구조 안내는 [docs/agent/README.md](../../docs/agent/README.md), `.silent/` 전체 구성은 [.silent/README.md](../README.md)에 있다.

## 구성

| 파일·폴더 | Git | 역할 |
| --- | --- | --- |
| [README.md](README.md) | 추적 | 이 문서 — 쓰는 법·경계·비밀값 규칙 |
| [TEMPLATE.md](TEMPLATE.md) | 추적 | 결정 요약·로컬 일지 복사용 템플릿 |
| [SHARED.md](SHARED.md) | 추적 | 정제된 공용 핵심 결정 요약(날짜·1~3줄·정본 링크, append-only) |
| `episodes/` | 제외 | 작업별 로컬 일지 `YYYY-MM-DD-<주제>.md` (로컬 전용 · 아직 없음) |
| `daily/` | 제외 | 하루 단위 로컬 메모 `YYYY-MM-DD.md` — 선택 (로컬 전용 · 아직 없음) |
| `local/` | 제외 | 에이전트·장비별 로컬 캐시·원시 로그 (`*.jsonl`, `*.sqlite3` 등) (로컬 전용 · 아직 없음) |
| `drafts/` | 제외 | `SHARED.md`로 올리기 전 임시 초안 (로컬 전용 · 아직 없음) |

```text
.silent/memory/
├─ README.md     # 이 문서 (추적)
├─ TEMPLATE.md   # 복사용 템플릿 (추적)
├─ SHARED.md     # 정제된 공용 결정 요약 (추적)
├─ episodes/     # 로컬 일지 — git 제외 (아직 없음)
├─ daily/        # 하루 단위 로컬 메모 — git 제외 (아직 없음)
├─ local/        # 에이전트·장비별 캐시·원시 로그 — git 제외 (아직 없음)
└─ drafts/       # 임시 초안 — git 제외 (아직 없음)
```

### 정제된 공용 vs 계속 쌓이는 로컬

- **추적(공용·경량)**: `README.md`·`TEMPLATE.md`·`SHARED.md` 뿐이다. 루트 `.gitignore`의 허용 목록(`/.silent/memory/*` + `!` 예외 3개)으로만 추적 파일을 늘린다.
- **제외(로컬 누적)**: 나머지 전부다. `/.silent/memory/*`가 기본으로 무시하므로 새 폴더·파일을 만들어도 커밋되지 않는다. 필요할 때 로컬에서 `mkdir -p .silent/memory/episodes`처럼 만든다(`.gitkeep` 없음).

## 무엇을 어디에 쓰나 (중복 방지)

| 기록할 내용 | 위치 | 비고 |
| --- | --- | --- |
| 지켜야 할 규칙·금지·판단 기준 | [AGENTS.md](../../AGENTS.md) · [.silent/rules/](../rules/README.md) | 메모리에만 두지 않는다. 반복된 교훈은 규칙으로 승격 |
| 반복 작업 순서 | [.agents/skills/](../../.agents/skills/README.md) | |
| 설계 이유·구조·규격(Why) | [docs/architecture/](../../docs/architecture/README.md) | 사람이 읽는 정본 |
| 실무 가이드·템플릿 | [docs/guides/](../../docs/guides/README.md) | |
| 앞으로 할 일 | [TODO.md](../../TODO.md) | 완료는 [TODO-archive.md](../../TODO-archive.md) |
| 릴리스 단위 변경 | [CHANGELOG.md](../../CHANGELOG.md) | |
| 결정·경험·회고(공용) | 이 폴더의 [SHARED.md](SHARED.md) | 정제된 요약 + 정본 링크 |
| 작업 일지·임시 정리(로컬) | `episodes/`·`drafts/` (git 제외) | 커밋하지 않음 |
| 실행 로그·런타임 상태 | `tmp/`(7일 TTL)·`logs/`·도구 폴더의 gitignore 경로 | 메모리가 아니다 |

- **에이전트 개인 메모리와 구분**: `MEMORY.md`와 하위 폴더의 `USER.md`(예: `devices/muse/home/hatch/`), Claude Code 자동 메모리(`~/.claude/projects/<프로젝트>/memory/MEMORY.md`)는 개인 것이다. 이 폴더는 **저장소 공용** 메모리다. `MEMORY.md`와 하위 폴더의 `USER.md`는 `.githooks/check-private-files.sh`가 커밋을 막는다. 루트 `USER.md`는 `silent`님의 공개 가능한 협업 선호만 적는 공개 문서로 허용한다.

## SHARED.md 작성 규칙

- 한 줄 = 한 결정: `- YYYY-MM-DD — 결정·배경 1~3문장. 근거: [정본 이름](상대경로)`
- 새 항목은 맨 아래에 추가(append-only). 기존 줄은 지우지 말고 바뀐 결정은 새 날짜 항목으로 남긴다.
- 정본 문서(규칙·`docs/`)에 이미 있는 내용을 복사하지 말고 링크만 건다. 정본과 어긋나면 정본이 우선이며 `SHARED.md`를 고친다.
- 규칙으로 승격한 교훈(지침·규칙·스킬에 반영됨)은 여기 남기지 말고 해당 정본 링크만 남긴다.
- 150줄 이하로 유지한다. 넘으면 오래된 항목을 정리하거나 `decisions/` 폴더로 분리한다(분리 시 `decisions/README.md` 필요).

## 로컬 일지(`episodes/`) 규칙

- 이름: `episodes/YYYY-MM-DD-<주제>.md` (한 파일 = 한 작업·주제). 여러 에이전트가 같은 파일을 동시에 고치지 않는다.
- [TEMPLATE.md](TEMPLATE.md)의 "로컬 일지" 블록을 복사해 쓴다.
- 로컬 전용이어도 **비밀값·개인정보는 여기에도 쓰지 않는다**(백업·동기화·`git add -f`로 샐 수 있다). 필요하면 값 대신 Bitwarden 항목명 같은 포인터만 적는다.
- `tmp/`처럼 7일 정리 대상이 아니다. 오래된 일지·초안 정리는 로컬에서 수동으로 한다.

## 추적 파일을 늘리는 방법 (명시적 3단계)

1. 루트 `.gitignore`의 `!/.silent/memory/<파일>` 예외 한 줄 추가(하위 폴더면 `!/.silent/memory/<dir>/` · `/.silent/memory/<dir>/*` · `!/.silent/memory/<dir>/README.md` 3줄).
2. `tests/test_gitignore_silent_memory.py`의 `TRACKED_ALLOWLIST`에 파일명 추가.
3. 이 문서의 구성 표·트리에 추가.

## 비밀값·개인정보

- 이 저장소는 공개 저장소다. 토큰·비밀번호·키·tailnet IP·실제 도메인·URL·이메일·로컬 사용자 경로·Discord 숫자 ID·실명·연락처·핸들을 어느 파일에도(로컬 일지 포함) 적지 않는다 ([SECURITY.md](../../SECURITY.md)).
- 커밋 전 검사: `.githooks/check-secrets.sh`(비밀값 리터럴·tailnet IP), `check-private-files.sh`(`MEMORY.md`·하위 폴더 `USER.md`), `check-runtime-log.sh`(`tmp/` 밖 `*.jsonl`·`*.log`), CI `security.yml`의 gitleaks.
- 검사에 걸린 줄을 통과시키려고 `secret-ok` 예외 주석을 쓰지 않는다. 값을 지우고 설정·정본 포인터로 바꾼다.

## 관련 문서

- [.silent/README.md](../README.md) — `.silent/` 전체 구성
- [docs/agent/README.md](../../docs/agent/README.md) — 사람이 읽는 3분할 안내
- [SECURITY.md](../../SECURITY.md) — 비밀값·개인정보·공개 저장소 경계
- [agent-workspace-structure.md](../../docs/architecture/agent-workspace-structure.md) — 워크스페이스 구조 설계
- [shared-context.md](../../docs/architecture/shared-context.md) — 런타임 공유 대화 맥락(3단계 장기 요약 메모리는 별개)
