# .kilo

Kilo CLI 전용 설정 디렉터리다. Kilo가 시작할 때 프로젝트 루트에서 읽는 설정, 커맨드, 에이전트, 스킬 원본을 둔다. 여러 AI 에이전트가 공유하는 자산은 스킬(`.agents/skills/`), 저장소 전용 에이전트 설정(`.silent/`), 문서(`docs/agent/`·`docs/architecture/`·`docs/guides/`)에 원본을 두고, `.kilo/`는 Kilo CLI가 자체적으로 인식하는 설정 전용 폴더다.

## 구조

```text
.kilo/
├─ kilo.jsonc      # Kilo 설정 (모델, 기본 에이전트, 권한, 압축 등)
├─ command/        # 슬래시 커맨드 정의 (`/이름`)
├─ agent/          # 서브에이전트 정의
├─ skills/         # Kilo 전용 스킬 (<이름>/SKILL.md)
├─ setup-script.ps1    # worktree 생성 시 1회 실행 (Windows)
├─ run-script.ps1      # Run 버튼 실행 스크립트 (Windows)
├─ .gitignore      # Git 추적 제외 파일
└─ .gitkeep        # 비어 있지 않은 커밋 유지를 위한 placeholder
```

| 파일/폴더 | 용도 | 비고 |
|-----------|------|------|
| `kilo.jsonc` | Kilo 설정 파일 | 주석 허용 JSON. 전역(`~/.config/kilo/kilo.jsonc`)보다 우선 |
| `command/` | 슬래시 커맨드 | `{command,commands}/**/*.md` glob로 로드 |
| `agent/` | 에이전트 정의 | `{agent,agents}/**/*.md` glob로 로드 |
| `skills/` | 스킬 | `{skill,skills}/<이름>/SKILL.md` |
| `setup-script.ps1` | worktree 셋업 | `.kilo/` worktree 생성 시 1회 실행 |
| `run-script.ps1` | Run 스크립트 | dev 서버·에뮬레이터 등 실행 |

Kilo가 설정 디렉터리를 찾는 순서(낮은 → 높은):

1. `remote well-known`
2. 전역: `~/.config/kilo/kilo.jsonc`
3. env `KILO_CONFIG`
4. 프로젝트 루트: `./kilo.json`, `./kilo.jsonc`
5. `.kilo/kilo.json`, `.kilo/kilo.jsonc` ← 이 폴더
6. `KILO_CONFIG_CONTENT`
7. managed (엔터프라이즈, 가장 높은 우선순위)

같은 키가 중복되면 **나중에 로드된 값이 덮어쓴다** (deep-merge + later wins).
