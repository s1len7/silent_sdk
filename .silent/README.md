# `.silent/` — 저장소 전용 에이전트 설정 원본

`silent_sdk`만의 에이전트 설정·정책 원본을 두는 폴더다. `AGENTS.md`·`.agents/skills/`처럼 다른 도구가 기본으로 탐색하는 업계 표준(de-jure)은 [`.agents/`](../.agents/README.md)에 두고, 표준 위치가 아닌 저장소 자체 규약(de-facto)은 이 폴더에 둔다. **`.silent/` 자체도 업계 표준이 아니라 `silent_sdk` 내부 규약**이다.

사람이 읽는 구조 안내는 [docs/agent/README.md](../docs/agent/README.md)에 있다.

## 구성

| 항목 | 역할 | 안내 |
| --- | --- | --- |
| `rules/` | 주제별 상세 규칙(How)과 에이전트별 전용 지침(`rules/agents/`) | [rules/README.md](rules/README.md) |
| `agents/` | Claude Code 전용 서브에이전트 정의 | [agents/README.md](agents/README.md) |
| `output-styles/` | Claude Code 전용 출력 스타일 정의 | [output-styles/README.md](output-styles/README.md) |
| `memory/` | 저장소 공용 메모리 — 정제된 공용 파일만 추적, 누적 로컬 기록은 git 제외 | [memory/README.md](memory/README.md) |
| `skills-lock.json` | adapted/external 스킬 출처·라이선스·로컬 해시 장부 | 아래 "두 `skills-lock.json`의 차이" |
| `README.md` | 이 문서 — `.silent/` 구성과 진입점 안내 | — |

```text
.silent/
├─ README.md            # 이 문서
├─ rules/               # 주제별 상세 규칙 (How) + agents/ (에이전트별 전용 지침)
├─ agents/              # Claude Code 서브에이전트 정의 (docs-reviewer.md)
├─ output-styles/       # Claude Code 출력 스타일 (silent-report.md)
├─ memory/              # 저장소 공용 메모리 (정제 공용 파일만 추적, 로컬 누적은 git 제외)
└─ skills-lock.json     # adapted/external 스킬 기록
```

## 도구가 읽는 방법

- **Claude Code**: `devices/desktop/scripts/lib-agent-rules.ps1`이 `.claude/rules`·`.claude/agents`·`.claude/output-styles` 정션을 이 폴더의 `rules/`·`agents/`·`output-styles/`로 연결한다(정션은 로컬 생성물이며 git에 올리지 않는다).
- **그 밖의 에이전트**: 루트 [AGENTS.md](../AGENTS.md)의 핵심 라우팅 표가 [rules/README.md](rules/README.md)를, [docs/agent/README.md](../docs/agent/README.md)의 상황별 상세 라우팅 표가 `.silent/rules/...`를 직접 가리킨다. `.agents/skills/`의 스킬도 `.silent/rules/`를 링크로 참조한다.
- 정션 소스가 `docs/agent/`에서 `.silent/`로 바뀌었으므로, 각 장비에서 셋업을 한 번 다시 실행해 정션 대상을 갱신한다.

## 두 `skills-lock.json`의 차이

이름이 같은 파일이 루트와 `.silent/`에 하나씩 있으며 역할이 다르다.

| 파일 | 정체 | 읽는 주체 |
| --- | --- | --- |
| 루트 `skills-lock.json` | `skills` CLI가 프로젝트 범위 설치를 기록하는 잠금 파일 | `skills` CLI, `tools/list-skills/list_skills.py` |
| `.silent/skills-lock.json` | 저장소가 직접 관리하는 adapted/external 스킬 장부(출처·커밋·라이선스·로컬 해시) | `tools/list-skills/list_skills.py`, `.githooks/check-skill-metadata.sh` |

## 배치 원칙

- 비밀값·토큰·장비별 런타임 상태·`config.json`은 `.silent/`에 두지 않는다. 그런 값은 기존 위치(`config/`, `.env`/vault, 각 도구의 `config.example.json`)에 둔다.
- 새 파일을 둘 위치는 3분할 기준을 따른다: 다른 도구가 자동 탐색하는 표준 위치 → `.agents/`, 저장소만의 에이전트 설정·규칙·장부 → `.silent/`, 사람이 읽는 설명 문서 → `docs/agent/`·`docs/architecture/`·`docs/guides/`.

## 관련 문서

- 저장소 공용 메모리: [memory/README.md](memory/README.md)
- 사람이 읽는 3분할 안내: [docs/agent/README.md](../docs/agent/README.md)
- 에이전트 표준 위치(`AGENTS.md` 로더·스킬): [.agents/README.md](../.agents/README.md)
- 정션·도구별 로딩 설계: [docs/architecture/agent-workspace-structure.md](../docs/architecture/agent-workspace-structure.md)
- 전체 색인: [llms.txt](../llms.txt)
