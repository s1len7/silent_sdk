---
name: org-reporting
description: 여러 AI 에이전트가 참여하는 점검·조사·구현 업무에서 팀원 → 부팀장 → 팀장 → silent님 순으로 보고를 취합·교차검증할 때 사용한다.
---

# 조직 보고 및 취합 절차 (`org-reporting`)

> 이 문서는 실행 순서(`How · 순서`)를 다룬다. 기본 경계(`What`)는 루트 [AGENTS.md](../../../AGENTS.md), 보고 형식·실행 경로·중간산출물 기준(`How · 기준`)은 [.agents/rules/reporting-and-writing.md](../../rules/reporting-and-writing.md)를 따른다.

## 1. 조직도 (1층 직책 / 2층 현재 발령)

조직개편이 있어도 **1층 보고체계는 그대로 두고 2층 발령 매핑만 교체**한다.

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

| 구분 | 직책 | 현재 담당 | 핵심 책임 |
| --- | --- | --- | --- |
| 1층 (불변) | 지시자 | `silent`님 | 업무 지시, 최종 의사결정·승인 |
| 2층 (매핑) | 팀장 | `Muse` (`Muse_Bot`) | 보안 게이트, 실기기 검증, 부팀장+팀원 최종 교차검증 및 보고 |
| 2층 (매핑) | 부팀장 | `Pickle` (`Pickle_Bot`) | 기획·구현 리드, 팀원 보고 1차 취합·교차검증 (`04:00 KST` 리셋) |
| 2층 (매핑) | 팀원 | CLI·클라우드 에이전트 | `~/silent_sdk`에서 작업 수행, 근거 기반 `[착수/중간/최종보고]` 제출 |

> `Pickle` 응답 불가·토큰 소진 시 `Muse`가 부팀장 1차 취합과 기획·구현까지 차순위 대행한다.

## 2. 보고 흐름 (시퀀스)

```mermaid
sequenceDiagram
    participant U as silent님 (지시자)
    participant W as 팀원 (CLI 에이전트)
    participant P as 부팀장 (Pickle)
    participant M as 팀장 (Muse)

    U->>W: 업무 지시 (@everyone / 개별)
    W-->>W: ~/silent_sdk 확인 (불가 시 예외 보고)
    W-->>W: 중간산출물 -> tmp/reports/
    W->>P: 3.1 팀원 보고 (근거·파일·줄 번호 포함)
    P-->>P: 3.2 취합 + origin/main 교차검증 + 중복 제거
    P->>M: [부팀장 보고] 진행/지연/미해결 + TOP 우선순위
    M-->>M: 3.3 부팀장 보고 + 팀원 원문 교차검증
    M->>U: [최종보고] 검증된 결론 + 선택지
```

## 3. 단계별 실행 절차

### 3.1 팀원 보고

1. 실행 위치가 `~/silent_sdk`(Windows: `~\silent_sdk`)인지 먼저 확인한다.
   - 접근 불가·읽기 권한 제한·셸 오류 등 예외가 있으면 억지로 추측하지 말고 `what`·`why`·영향을 포함해 즉시 예외 보고한다.
2. 긴 분석 결과나 임시 파일은 `tmp/reports/YYYY-MM-DD-<주제>-<에이전트>.md`에 저장한다.
3. 보고에는 근거(파일 경로·줄 번호·명령 출력·확인/미확인 구분)를 담고 `[착수보고]`·`[최종보고]` 형식을 지킨다.

### 3.2 [부팀장] 팀원 보고 취합 + 교차검증

1. 수집한 팀원 보고를 **진행 / 지연 / 미해결 / 예외**로 분류한다.
2. 팀원이 주장한 핵심 버그·수치는 `origin/main` 실제 파일·테스트로 직접 교차검증한다 (중복 지적은 하나로 합친다).
3. 팀원들이 놓친 항목이 있으면 추가 확인해 `[부팀장 보고]`로 묶고, 즉시 수정 추천 TOP 항목을 추려 팀장에게 올린다.

### 3.3 [팀장] 부팀장 보고 + 팀원 보고 취합 + 교차검증

1. `[부팀장 보고]`와 팀원 원문을 대조해 누락·충돌·오탐을 걸러낸다.
2. 실기기(`desktop` 등) 확인이 필요한 항목이나 보안 게이트 대상(비밀값·외부 발송·force push 등)을 분리한다.
3. `silent`님께 검증된 결론과 다음 결정 선택지(추천안·이유 포함)를 최종 보고한다.
4. 보고가 끝나면 `tmp/reports/`의 중간산출물을 정리한다 (다른 에이전트가 계속 읽어야 할 때만 보관 사유를 명시).

## 4. 수도코드

```python
def run_org_reporting(task, members, deputy_lead, team_lead):
    # 3.1 팀원 보고
    member_reports = []
    for agent in members:
        cwd_ok, reason = agent.ensure_cwd("~/silent_sdk")
        if not cwd_ok:
            member_reports.append(agent.report_exception(task, reason))
            continue

        artifact = f"tmp/reports/{today()}-{task.slug}-{agent.name}.md"
        result = agent.execute(task, artifact_path=artifact)
        member_reports.append(agent.format_report(result, verified_only=True))

    # 3.2 [부팀장] 1차 취합 + 교차검증
    if deputy_lead.is_available():
        deputy_report = deputy_lead.aggregate_and_verify(
            reports=member_reports,
            source="origin/main",
            dedupe=True,
            find_missed=True,
        )
    else:
        # 부팀장 토큰 소진·응답 불가 시 팀장 직행
        deputy_report = None

    # 3.3 [팀장] 최종 취합 + 교차검증 + silent님 보고
    final_report = team_lead.cross_check_and_summarize(
        deputy_report=deputy_report,
        raw_member_reports=member_reports,
        require_device_check=True,
        require_security_gate=True,
    )
    team_lead.send_to_user(final_report)
    cleanup_temp_artifacts("tmp/reports/", keep_if_referenced=True)
```
