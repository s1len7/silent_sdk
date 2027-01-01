# 에이전트별 전용 지침

에이전트별 전용 규칙의 단일 정본을 두는 폴더다. 공통 지침은 루트 [AGENTS.md](../../../../AGENTS.md)와 [docs/agent/rules/README.md](../README.md)를 우선하고, 이 폴더에는 해당 에이전트에만 적용되는 역할·경계·소통·실행 규칙만 둔다.

- `docs/agent/agents/`는 Claude Code 서브에이전트 정의 자리이며 에이전트별 전용 지침과 섞지 않는다.

| 파일 | 대상 | 내용 |
| --- | --- | --- |
| [muse.md](muse.md) | `Muse` | Muse 전용 규칙 정본 (환경·보안 경계·보안 저장소(Secure Vault), 보고·커밋·실행 규칙, 전용 스킬 라우팅, 추적·프로액티브 정의) |
| [pickle.md](pickle.md) | `Pickle` | Pickle 전용 규칙 정본 (역할·조직도·대표 호칭·위임, 보고·소통, 실행 환경 제약과 우회 경로, 가족 피클 협업 경계, 앱 UI(GUI) 기능 표 포인터) |
