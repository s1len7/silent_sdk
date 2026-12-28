# .hermes

Hermes Agent가 이 저장소에서 읽는 위치와, Hermes 홈 폴더 구조를 정리한 문서다.

이 폴더에는 지금 이 `README.md`만 있다. Hermes 전용 프로젝트 스킬이 필요해지면 `.hermes/skills/` 아래에 둔다. 공통 스킬 원본은 [`.agents/skills/`](../.agents/skills/)이며, 같은 스킬을 양쪽에 중복해서 두지 않는다.

## Hermes가 이 저장소에서 읽는 것

| 위치 | 읽는 것 | 조건 |
| --- | --- | --- |
| `.hermes/skills/` | Hermes 전용 프로젝트 스킬 | 저장소 신뢰 필요 |
| `.agents/skills/` | 도구 간 공유 프로젝트 스킬 | 저장소 신뢰 필요 |
| `.hermes.md` 또는 `HERMES.md` | Hermes 전용 프로젝트 지침 (최우선) | 있으면 `AGENTS.md` 대신 읽음 |
| `AGENTS.override.md` | 개인용 지침 덮어쓰기 | 있으면 `AGENTS.md` 대신 읽음 |
| `AGENTS.md` | 프로젝트 지침 | 하위 폴더 것까지 사슬로 이어 읽음 |
| `CLAUDE.md`, `.cursorrules` | 다른 도구용 지침 | 위 파일이 없을 때만 읽음 |

- 프로젝트 루트는 `.git`이 있는 가장 가까운 상위 폴더이다.
- 프로젝트 스킬은 처음에 자동으로 읽지 않는다. `hermes skills trust`로 저장소를 한 번 신뢰해야 하며, 신뢰 목록은 Hermes 홈 `config.yaml`의 `skills.trusted_project_dirs`에 저장된다.
- 프로젝트 스킬이 홈 스킬보다 우선한다. 같은 이름이면 저장소 쪽이 이긴다.
- `.agents/commands/`, `.agents/rules/`처럼 스킬이 아닌 폴더는 Hermes가 읽지 않는다. 필요한 내용은 루트 [`AGENTS.md`](../AGENTS.md)에 경로를 적어 안내한다.
- 이 폴더의 설정·기억 파일은 읽지 않는다. 설정과 기억은 Hermes 홈 폴더 것만 읽는다.

## Hermes 홈 폴더 구조

설정·기억·스킬·세션이 홈 폴더 하나에 모여 있다. Linux는 `~/.hermes/`, Windows는 `%LOCALAPPDATA%\hermes`이며, `HERMES_HOME` 환경 변수로 바꿀 수 있다.

```text
~/.hermes/   (Windows: %LOCALAPPDATA%\hermes)
├─ [config.yaml](../../AppData/Local/hermes/config.yaml)           # 설정 (모델·터미널·TTS 등, 비밀값 제외)
├─ [.env](../../AppData/Local/hermes/.env)                         # API 키와 비밀값
├─ [auth.json](../../AppData/Local/hermes/auth.json)               # OAuth 자격 증명 (Nous Portal 등)
├─ [SOUL.md](../../AppData/Local/hermes/SOUL.md)                   # 에이전트 정체성·말투 (시스템 프롬프트 1번 자리)
├─ [memories/](../../AppData/Local/hermes/memories/)               # 영구 기억 (MEMORY.md, USER.md)
├─ [skills/](../../AppData/Local/hermes/skills/)                   # 스킬 (<분류>/<이름>/SKILL.md)
├─ [cron/](../../AppData/Local/hermes/cron/)                       # 예약 작업
├─ [sessions/](../../AppData/Local/hermes/sessions/)               # 게이트웨이 세션
├─ [logs/](../../AppData/Local/hermes/logs/)                       # 로그 (비밀값 자동 가림)
├─ [state.db](../../AppData/Local/hermes/state.db)                 # 세션 저장소 (SQLite)
├─ profiles/                                                      # 프로필별 격리 공간
│  └─ <이름>/                                                     # 프로필마다 같은 구조를 한 번 더 반복
│     ├─ config.yaml                                              # 프로필 설정 (예시 경로)
│     └─ memories/                                                # 프로필 기억 (예시 경로)
├─ skins/                                                         # 테마 (아직 없음)
├─ [desktop-plugins/](../../AppData/Local/hermes/desktop-plugins/) # 데스크톱 앱 UI 플러그인
└─ [hermes-agent/](../../AppData/Local/hermes/hermes-agent/)       # 소스 코드 (git 설치인 경우)
```

## 스킬 위치

- 기본 위치는 홈 폴더의 `skills/<분류>/<이름>/SKILL.md`이다. 분류 폴더가 한 층 더 있는 점이 [Agent Skills 표준](https://agentskills.io/specification)과 다르다. 스킬 형식 자체는 표준과 호환된다.
- 홈 `config.yaml`의 `skills.external_dirs`에 `~/.agents/skills` 같은 외부 폴더를 적으면 함께 스캔한다.
- 우선순위는 프로젝트 스킬, 홈 스킬, `skills.create_dir`, `skills.external_dirs` 순이다.
- 새 스킬은 홈 `skills/`에 만들어진다. 프로젝트 스킬 폴더는 저장소 소유로 취급해 자동 정리 대상에서 제외된다.

## 프로젝트 지침 파일

- 우선순위는 `.hermes.md`(`HERMES.md`도 같은 파일) → `AGENTS.override.md` → `AGENTS.md` → `CLAUDE.md` → `.cursorrules` 순이며, 세션마다 하나만 읽는다.
- `AGENTS.md`는 루트부터 작업 폴더까지, 하위 폴더 것을 순서대로 합쳐 읽는다.
- `SOUL.md`는 프로젝트에 두지 않는다. Hermes 홈 폴더 것만 읽는다.

## 참고

- [Hermes Configuration](https://hermesagent.com/docs/user-guide/configuration) — 홈 폴더 구조와 설정
- [Hermes Skills System](https://hermesagent.com/docs/user-guide/features/skills) — 스킬 위치, 외부 폴더, 프로젝트 스킬 신뢰
- [Hermes Context Files](https://hermesagent.com/docs/user-guide/features/context-files) — 프로젝트 지침 파일 우선순위
- [Agent Skills Specification](https://agentskills.io/specification) — 스킬 폴더 표준 구조
