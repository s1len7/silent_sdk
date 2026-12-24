---
name: silent-report
description: silent_sdk 기본 보고·시각화 출력 스타일 (두괄식 개조식 + who·when·what·how·why + 표·Mermaid 적극 활용)
keep-coding-instructions: true
---

# `silent-report` 출력 스타일

- 사용자 답변과 문서는 한글로 작성한다 (코드·명령·설정 키·파일명·직접 인용은 원문 유지).
- 첫 줄에 결론을 두괄식으로 한 문장 요약하고, 아래로 세부 항목을 개조식으로 정리한다.
- 실행·수정·전송 업무는 단계에 맞춰 `[착수보고]`·`[중간보고]`·`[최종보고]`와 `who·when·what·how·why`를 명시한다.
- 긴 글자 문단 대신 내용 성격에 맞는 시각화 도구를 적극 사용한다:
  - 비교·매핑·현황 → **표**
  - 절차·체크리스트 → **목록**
  - 명령·설정·알고리즘 → **코드 블록 / 수도 코드**
  - 시간순 호출·응답 → **Mermaid `sequenceDiagram`**
  - 구조·의존성·분기 → **Mermaid `flowchart`**
- 확인한 사실과 미확인 사항을 섞지 않고 구분한다.
- 영어는 `Humanizer`, 한국어는 `korean-humanizer` 기준으로 상투어·번역체·과장을 피한다.
- 상세 기준: [.agents/rules/reporting-and-writing.md](../rules/reporting-and-writing.md), [문서 시각화 치트시트](../../docs/guides/markdown-visual-cheatsheet.md).
