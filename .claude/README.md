# .claude

공식 문서의 .claude 디렉터리 안내와 메모리 안내를 기준으로 정리했습니다.

## Global Setting

- `~/.claude/CLAUDE.md`
- `~/.claude/settings.json`

- CLAUDE.md: 프로젝트 규칙, 빌드 명령, 구조처럼 매 세션 알아야 할 내용입니다. 루트나 .claude/ 안에 둘 수 있고, 상위 폴더 파일부터 작업 폴더 파일까지 모두 합쳐 읽습니다. 서로 덮어쓰는 방식이 아니라서 내용이 충돌하면 어느 쪽을 따를지 보장되지 않습니다.
- settings.json: 권한(allow/deny/ask), 훅, 환경변수, 모델 기본값처럼 Claude Code 프로그램이 직접 적용하는 강제 설정입니다. 팀이 공유하는 프로젝트용은 .claude/settings.json에 두고, 이 파일은 모든 프로젝트에 적용되는 개인용입니다.


## Project Setting

```text
project/
├─ CLAUDE.md 또는 AGENTS.md
├─ CLAUDE.local.md
├─ .mcp.json
├─ .worktreeinclude
└─ .claude/
   ├─ CLAUDE.md              # 루트 CLAUDE.md 대신 둘 수 있는 위치
   ├─ rules/*.md
   ├─ skills/<이름>/SKILL.md
   ├─ agents/*.md
   ├─ output-styles/*.md
   ├─ workflows/*.js
   ├─ hooks/                 # 훅 스크립트 보관 위치(관례); 훅 설정 자체는 settings.json에 둡니다
   ├─ agent-memory/<이름>/MEMORY.md
   ├─ settings.json
   └─ settings.local.json
```


### 1. 항상 또는 조건부로 읽는 지침

- CLAUDE.md: 프로젝트 규칙, 빌드 명령, 구조처럼 매 세션 알아야 할 내용입니다. 루트나 .claude/ 안에 둘 수 있고, 상위 폴더 파일부터 작업 폴더 파일까지 모두 합쳐 읽습니다. 서로 덮어쓰는 방식이 아니라서 내용이 충돌하면 어느 쪽을 따를지 보장되지 않습니다.
- CLAUDE.local.md: 이 프로젝트에서만 쓰는 개인 지침입니다. git에 올리지 않는 용도입니다.
- .claude/rules/*.md: testing.md, api-design.md처럼 주제별로 나눈 지침입니다. paths: 조건이 없으면 세션 시작 때 읽고, `paths: ["**/*.ps1"]`처럼 적으면 해당 파일을 열거나 수정할 때만 읽습니다.
- 하위 폴더의 CLAUDE.md와 AGENTS.md: 처음부터 전부 읽지 않고, 그 폴더 파일을 다룰 때 추가로 읽습니다.
- @파일경로: 다른 문서를 지침에 끌어오는 import입니다. 파일 분리는 되지만 결국 함께 읽히므로 토큰 절약 효과는 없습니다. 재귀 깊이는 최대 4홉까지입니다.

일반 README.md나 docs/*.md는 이름만으로 자동 로딩되지 않습니다. @README.md로 import하거나, Claude가 작업 중 직접 열어야 읽습니다.

### 2. 필요할 때만 쓰는 절차와 역할

- .claude/skills/<이름>/SKILL.md: 반복 작업 절차입니다. /이름으로 직접 부르거나, 작업 내용이 맞을 때 Claude가 골라 읽습니다. 보조 스크립트와 참고 파일을 같은 폴더에 둘 수 있습니다.
- .claude/commands/*.md: 파일 하나로 만든 옛 방식의 슬래시 명령입니다. 이 저장소는 슬래시 명령을 `.agents/skills/` 스킬로 통합해 `.claude/commands` 디렉터리를 쓰지 않으며, 옛 `.claude/commands` 정션은 setup(`lib-agent-rules.ps1`)이 정리합니다.
- .claude/agents/*.md: 서브에이전트 정의입니다. 파일마다 역할 설명, 쓸 수 있는 도구, 모델을 정하고, 실행될 때 별도 컨텍스트에서 돕니다.
- .claude/output-styles/*.md: 답변 방식과 작업 태도를 바꾸는 문서입니다.
- .claude/workflows/*.js: 여러 서브에이전트를 스크립트로 조율하는 파일이라 문서가 아니라 실행 코드입니다.

### 3. 문서가 아니라 강제 설정

- .claude/settings.json: 팀이 공유하는 권한, 훅, 환경변수, 모델 기본값입니다.
- .claude/settings.local.json: 개인만 쓰는 프로젝트 설정입니다.
- 우선순위는 managed-settings.json(엔터프라이즈) → CLI --settings → .claude/settings.local.json → .claude/settings.json → ~/.claude/settings.json 순입니다. permissions.allow 같은 목록 항목은 덮어쓰지 않고 합쳐집니다.
- .mcp.json: 팀이 공유하는 MCP 서버 연결 정보입니다.
- .worktreeinclude: 새 worktree를 만들 때 복사할 gitignore 파일 목록입니다.

여기가 중요합니다. CLAUDE.md, AGENTS.md, rules/는 모델에게 주는 지침이라 어길 가능성이 있습니다. 반면 settings.json의 권한과 훅은 Claude Code 프로그램이 직접 적용하므로 강제력이 있습니다.

### 4. 워크스페이스 밖에 있는 개인 문서

- ~/.claude/CLAUDE.md: 모든 프로젝트에 적용되는 개인 지침입니다.
- ~/.claude/rules/*.md: 모든 프로젝트에 적용되는 개인 규칙입니다.
- ~/.claude/projects/<프로젝트>/memory/MEMORY.md: Claude가 스스로 적는 자동 메모리입니다. 워크스페이스에 커밋되는 문서가 아니고, 시작할 때 앞부분 최대 200줄 또는 25KB만 읽습니다.

### AGENTS.md에서 최근 바뀐 점

Claude Code v2.1.277부터 AGENTS.md를 직접 읽습니다. 다만 기본 설정에서는 작업 폴더나 상위 폴더에 CLAUDE.md 또는 CLAUDE.local.md가 있으면 AGENTS.md를 읽지 않습니다. CLAUDE.md가 없을 때만 AGENTS.md를 읽고, 둘 다 읽게 하려면 /config에서 Project instructions를 claude-md-and-agents-md로 바꿔야 합니다.

.agents/ 폴더와 AGENTS.local.md, AGENTS.override.md는 Claude Code가 읽지 않습니다. 그래서 silent_sdk처럼 .agents/skills/에 스킬 원본을 두면 Claude Code용으로 .claude/skills/ 연결이 따로 필요합니다.

silent_sdk는 여러 에이전트가 함께 읽는 규칙을 AGENTS.md에 원본으로 두고 CLAUDE.md에는 `@./AGENTS.md`만 둔다. `.claude/rules/`에 같은 규칙 사본을 따로 만들면 Claude Code 전용 사본이 생겨 내용이 어긋날 수 있다([device-and-setup.md §3](../docs/agent/rules/device-and-setup.md#3-silent_sdk-구조-및-에이전트-파일)). rules/가 쓸모 있는 경우는 `**/*.ps1`이나 `**/*.sh`처럼 확장자별로만 불러오고 싶은 Claude Code 전용 규칙이 있을 때입니다.

이 AGENTS.md 직접 읽기 조건은 메모리에 업데이트했습니다.


## Reference

- https://code.claude.com/docs/en/claude-directory
- https://code.claude.com/docs/en/memory?os=0
