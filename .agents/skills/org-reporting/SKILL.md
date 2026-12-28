---
name: org-reporting
description: 여러 AI 에이전트가 참여하는 점검·조사·구현 업무에서 팀원 → 부팀장 → 팀장 → silent님 순으로 보고를 취합·교차검증할 때 사용한다.
metadata:
  author: silent
  origin: custom
---

# 조직 보고 및 취합 절차 (`org-reporting`)

> 이 문서는 실행 순서(`How · 순서`)를 다룬다. 기본 경계(`What`)는 루트 [AGENTS.md](../../../AGENTS.md), 보고 형식·실행 경로·중간산출물 기준(`How · 기준`)은 [.agents/rules/reporting-and-writing.md](../../rules/reporting-and-writing.md), CLI 팀원 공용 업무지침은 [.agents/rules/team-member-guide.md](../../rules/team-member-guide.md), **직책-담당 에이전트 매핑 정본**은 [docs/architecture/org-chart.md](../../../docs/architecture/org-chart.md)를 따른다.

## 1. 보고 흐름 (시퀀스)

> 현재 `팀장`·`부팀장`·`팀원`이 누구인지는 이 문서에 적지 않고 [조직도 정본](../../../docs/architecture/org-chart.md)을 참조한다.

```mermaid
sequenceDiagram
    participant U as 지시자 (silent님)
    participant W as 팀원 (CLI 에이전트)
    participant P as 부팀장
    participant M as 팀장

    U->>W: 업무 지시 (@everyone / 개별)
    W-->>W: ~/silent_sdk 확인 (불가 시 예외 보고)
    W-->>W: 중간산출물 -> tmp/reports/
    W->>P: 3.1 팀원 보고 (근거·파일·줄 번호 포함)
    P-->>P: 3.2 취합 + origin/main 교차검증 + 중복 제거
    P->>M: [부팀장 보고] 진행/지연/미해결 + TOP 우선순위
    M-->>M: 3.3 부팀장 보고 + 팀원 원문 교차검증
    M->>U: [최종보고] 검증된 결론 + 선택지
```


## 2. 단계별 실행 절차

### 3.1 팀원 보고

1. 실행 위치가 `~/silent_sdk`(Windows: `~\silent_sdk`)인지 먼저 확인한다.
   - 접근 불가·읽기 권한 제한·셸 오류 등 예외가 있으면 억지로 추측하지 말고 `what`·`why`·영향을 포함해 즉시 예외 보고한다.
2. 긴 분석 결과나 임시 파일은 `tmp/reports/YYYY-MM-DD-<주제>-<에이전트>.md`에 저장한다.
3. 보고에는 근거(파일 경로·줄 번호·명령 출력·확인/미확인 구분)를 담고 [보고서 양식](../../../docs/guides/agent-report-template.md)(서면·채팅)을 따른다.

### 3.2 [부팀장] 팀원 보고 취합 + 교차검증

1. 수집한 팀원 보고를 **진행 / 지연 / 미해결 / 예외**로 분류한다.
2. 팀원이 주장한 핵심 버그·수치는 `origin/main` 실제 파일·테스트로 직접 교차검증한다 (중복 지적은 하나로 합친다).
3. 팀원들이 놓친 항목이 있으면 추가 확인해 `[부팀장 보고]`로 묶고, 즉시 수정 추천 TOP 항목을 추려 팀장에게 올린다.

### 3.3 [팀장] 부팀장 보고 + 팀원 보고 취합 + 교차검증

1. `[부팀장 보고]`와 팀원 원문을 대조해 누락·충돌·오탐을 걸러낸다.
2. 실기기(`desktop` 등) 확인이 필요한 항목이나 보안 게이트 대상(비밀값·외부 발송·force push 등)을 분리한다.
3. `silent`님께 검증된 결론과 다음 결정 선택지(추천안·이유 포함)를 최종 보고한다.
4. 보고가 끝나면 `tmp/reports/`의 중간산출물을 정리한다 (다른 에이전트가 계속 읽어야 할 때만 보관 사유를 명시).

## 3. 수도코드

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

## 4. 아이폰 우선 표시 규칙

- 채팅 보고는 **아이폰 1화면** 기준으로 작성한다(본문 = 요약, 상세 = PC 포인터).
- 첫 줄에 결론(`PASS / FAIL / 미확인`)과 핵심 수치만 먼저 쓴다.
- **3열 이상 와이드 표 금지** — 짧은 불릿(항목당 1~2줄) 또는 2열 표만 쓴다.
- 긴 로그·코드·diff 붙여넣기 금지(핵심 **5줄 이내**만 발췌).
- 전체 로그·큰 표·전체 diff는 **GitHub 링크 / 커밋 SHA / 파일 경로 / `mermaid.live` 링크** 1줄로 연결해 필요 시 데스크톱에서 보게 한다.
- 긴 URL은 생 URL 대신 마크다운 링크(`[라벨](https://...)`)로 축약해 표시한다 (예: 커밋 SHA·상대 파일 경로를 라벨로 사용).

## 5. 보고 수준 표기 (로그 표준 통합)

- **정본 참조**: [.agents/rules/coding-and-logging.md](../../rules/coding-and-logging.md) §6의 4단계(`debug` / `info` / `warn` / `error`)를 그대로 재사용한다. 별도 태그(`[STOP]`·`fatal` 등)를 새로 만들지 않는다.
- **터미널·CLI 안전 원칙**: 소문자 ASCII 대괄호 태그만 사용한다(이모지 금지, `cp949`/PowerShell 깨짐 방지).
  - `[error]` — **즉시 중단·오방향·잘못된 화면** (일반 설명보다 맨 위 첫 줄 + 다음 줄에 취할 행동 1줄)
  - `[warn]` — 진행은 가능하나 주의·재확인 필요
  - `[info]` — 정상 진행·완료 요약
  - `[debug]` — 원인 분석 상세(기본 생략, 요청·PC 포인터용)
- **채팅 UI**(iPhone·Discord·Slack)에서는 가독성용 굵은 글씨만 허용한다(예: `**[error] 잘못된 화면이에요 — Cancel 눌러 주세요**`). 일반 주의·추측에는 `[error]`를 남발하지 않는다.
