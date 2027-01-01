---
name: open-work
description: 착수 후 닫히지 않은 열린 업무를 점검한다 (`/open-work`).
metadata:
  author: silent
  origin: custom
---

# `/open-work`

착수·중간 보고 후 최종·실패·취소 보고로 닫히지 않은 업무를 점검한다.

1. 열린 업무 장부와 각 방의 최근 보고를 대조한다. 장부 위치와 규칙은 [docs/agent/rules/reporting-and-writing.md](../../../docs/agent/rules/reporting-and-writing.md)를 따른다.
2. 업무마다 방·주제, 착수 시각, 마지막 중간 보고, 다음 보고 기한, 막힌 사유를 확인한다.
3. 기한이 지난 업무와 차단 상태 업무를 앞에 둔다. 잊힌 것인지 수동 완료된 것인지 확인할 항목으로 표시한다.
4. 보고 형식: 긴급·일일·주간 3단계로 나눠 개조식으로 나열한다. 이 명령만으로 업무를 닫지 않는다.
