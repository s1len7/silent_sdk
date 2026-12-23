# .agents

특정 에이전트에 묶지 않는 AI 에이전트 스킬 원본을 두는 폴더다. 규칙은 루트 [AGENTS.md](../AGENTS.md)에 있고, 이 폴더의 스킬은 그 규칙을 지키는 절차만 담는다. 지침·스킬·서브에이전트·MCP 등록 구조는 [AI 에이전트 워크스페이스 문서 구조](../docs/architecture/agent-workspace-structure.md)를 본다.

## 구조

```text
.agents/
└─ skills/
   └─ <이름>/
      └─ SKILL.md
```

- `.agents/`는 git에 추적된다. Codex·OpenCode·Kilo·Gemini CLI·Antigravity·Kiro CLI 3.7.1 이상·Junie(신뢰한 프로젝트)가 저장소에서 바로 읽는 공통 위치다.
- Claude Code는 `.claude/skills`만 읽으므로, 그 경로는 `.agents/skills`를 가리키는 링크(junction)로 둔다. `.claude/`는 git에 올리지 않으므로 링크는 각 PC에만 있다.
- 저장소 밖에서 일하는 에이전트(예: OpenClaw)에는 장비 setup이 그 에이전트의 스킬 폴더로 복사한다.
- 스킬을 쓰는 스크립트는 이 폴더가 없어도 실패하지 않게 만든다.

## 스킬 목록

| 스킬 | 쓰는 때 |
| --- | --- |
| [dotenv-secret](skills/dotenv-secret/SKILL.md) | 스크립트가 `.env` 비밀값을 화면·로그·문서에 남기지 않고 읽어 쓸 때 |
| [free-model-check](skills/free-model-check/SKILL.md) | 에이전트에 쓸 AI 모델을 고르거나 바꾸기 전에 무료 여부와 도구 호출을 실제 요청으로 시험할 때 |
| [git-commit-push](skills/git-commit-push/SKILL.md) | silent_sdk나 파생 저장소에서 커밋·푸시를 요청받았을 때 |
| [home-assistant](skills/home-assistant/SKILL.md) | NAS(ds218plus)의 Home Assistant를 점검·수정할 때 |
| [openclaw-ops](skills/openclaw-ops/SKILL.md) | 로컬 OpenClaw Gateway(desktop)를 점검·운영할 때 |
| [oss-review](skills/oss-review/SKILL.md) | 오픈소스를 새로 고르거나, 이미 쓰는 것을 설치·업데이트·제거하기 전 |
| [ps-setup-module](skills/ps-setup-module/SKILL.md) | Windows setup 모듈(`setup-<기능>.ps1`)을 새로 만들거나 고칠 때 |
| [skill-creator](skills/skill-creator/SKILL.md) | 새 스킬을 만들거나 기존 스킬을 크게 고칠 때 |
| [test-method](skills/test-method/SKILL.md) | 시험·진단·원인 찾기를 할 때 |
| [windows-headless](skills/windows-headless/SKILL.md) | 장비 작업을 사용자 화면·키보드 포커스를 방해하지 않고 창 없이 실행할 때 |

`skill-creator`는 이름이 같은 스킬이 둘 있다. Claude Code는 전역 플러그인 원본(`example-skills:skill-creator`)을 참조하고, 나머지 에이전트는 이 저장소 공유본을 참조한다. 전역 `~/.agents/skills/skill-creator/` 원본은 공유본보다 우선하지 않는다.

## 새 스킬을 추가할 때

- 원본은 `.agents/skills/<이름>/SKILL.md`에 둔다. frontmatter에 `name`(폴더 이름과 같게, 영문 소문자·숫자·하이픈)과 `description`을 넣고, 본문은 한글로 쓴다.
- `description`은 쓰는 작업을 좁고 구체적으로 적는다. 넓으면 상관없는 작업에서도 본문을 불러와 토큰이 낭비된다.
- 스킬에는 규칙을 다시 적지 말고 절차만 담는다. 스킬과 AGENTS.md가 충돌하면 AGENTS.md를 따르고, 충돌을 보고한 뒤 스킬을 고친다.
- 내용은 실제 작업에서 얻은 것만 담는다. 모델이 이미 아는 일반 지식이나 해보지 않은 추측은 넣지 않는다.
- 만드는 절차는 [skill-creator](skills/skill-creator/SKILL.md)를 따른다.
