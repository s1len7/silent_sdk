# AI 에이전트 조직도 (정본)

> **단일 정본 (Single Source of Truth)**: 직책(`지시자` · `팀장` · `부팀장` · `팀원`)과 현재 담당 에이전트 매핑은 **이 문서 한 곳에만** 적는다.
> 다른 문서·규칙·스킬에서는 담당자 이름을 직책에 하드코딩하지 않고 직책명만 쓰며, 조직 개편 시 이 문서의 **2층 매핑 표와 Mermaid 노드**만 수정한다.
> - 다중 에이전트 보고·취합 절차: [.agents/skills/org-reporting/SKILL.md](../../.agents/skills/org-reporting/SKILL.md)
> - 에이전트별 기술 특징·한계: [agent-profiles.md](agent-profiles.md)

## 조직도 (1층 직책 / 2층 현재 발령)

```mermaid
%%{init: {'theme': 'base', 'flowchart': {'curve': 'stepAfter'}, 'themeVariables': {'lineColor': '#64748B', 'fontSize': '14px'}}}%%
flowchart TB
    S["지시자<br/>silent님"]

    S --> L1["팀장<br/>Muse (Muse_Bot)"]
    S --> L2["부팀장<br/>Pickle (Pickle_Bot)"]

    L1 --> M["로컬·클라우드 팀원 (CLI 에이전트)"]
    L2 --> M

    M --> C1["Cline"]
    M --> C2["Hermes"]
    M --> C3["OpenCode · Kilo · Junie · Freebuff"]
    M --> C4["Devin · Kiro · Grok · Codex · Antigravity · Reason"]
    M --> C5["Plug and AI · DuckChat · Aside"]

    classDef ceo fill:#0F172A,stroke:#0F172A,color:#FFFFFF
    classDef lead fill:#DBEAFE,stroke:#2563EB,color:#1E3A8A
    classDef group fill:#F1F5F9,stroke:#94A3B8,color:#334155
    classDef leaf fill:#FFFFFF,stroke:#CBD5E1,color:#0F172A
    class S ceo
    class L1,L2 lead
    class M group
    class C1,C2,C3,C4,C5 leaf
```

## 현재 발령 매핑

| 구분 | 직책 | 현재 담당 | 핵심 책임 |
| --- | --- | --- | --- |
| 1층 (불변) | 지시자 | `silent`님 | 업무 지시, 최종 의사결정·승인 |
| 2층 (매핑) | 팀장 | `Muse` (`Muse_Bot`) | 보안 게이트, 실기기 검증, 부팀장+팀원 최종 교차검증 및 보고 |
| 2층 (매핑) | 부팀장 | `Pickle` (`Pickle_Bot`) | 기획·구현 리드, 팀원 보고 1차 취합·교차검증 (`04:00 KST` 리셋) |
| 2층 (매핑) | 팀원 | CLI·클라우드 에이전트 | `~/silent_sdk`에서 작업 수행, 근거 기반 `[착수/중간/최종보고]` 제출 |

> 부팀장 응답 불가·토큰 소진 시 팀장이 부팀장 1차 취합과 기획·구현까지 차순위 대행한다.
