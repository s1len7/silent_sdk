---
name: mermaid-diagram
description: 아키텍처·흐름·시간축 Mermaid 다이어그램을 작성해 PNG와 `mermaid.live` 링크를 함께 제공하고 렌더링 결과를 직접 검수할 때 쓴다.
metadata:
  author: silent
  origin: custom
---

# Mermaid 다이어그램 작성·검수 절차

## 언제 쓰나

- 구조도(`flowchart`), 시퀀스(`sequenceDiagram`), 시간축(`gantt`)을 새로 그리거나 문서의 ASCII 그림을 Mermaid로 교체할 때
- 지시자에게 모바일용 `PNG`와 데스크톱용 `mermaid.live` 링크를 동시에 전달할 때

## 사전 보안 원칙

- 다이어그램 노드·라벨·주석에 실제 이메일 주소, 실 도메인/URL, 숫자 ID, 사용자명 경로를 넣지 않는다.
- 예시가 필요하면 `Gmail (전용 별칭)`, `<host>`, `example.com` 같은 일반 표기만 사용한다.

## 실행 순서

1. **유형·방향 결정**
   - 계층형 구조도는 `flowchart TB`(세로) 또는 `flowchart LR`(가로)을 용도에 맞게 고르고, 연결선마다 **단방향(`-->`)과 양방향(`<-->`)**을 구분해 표기한다.
   - 미검증 경로는 지우거나 사실처럼 그리지 말고 `%% TODO ...` 주석으로 남겨 둔다.
   - 시간축(`sync`/`async`/`parallel`) 비교는 ASCII 막대 대신 `gantt`를 사용한다.
2. **레이아웃·가독성 보정**
   - `flowchart`는 계층별 `subgraph`로 묶고 직각 선이 필요하면 `%%{init: {'flowchart': {'curve': 'step'}}}%%`를 적용한다.
   - `gantt`는 짧은 라벨과 `tickInterval 1second` 같은 명시적 눈금으로 `00s` 중복과 글자 겹침을 막는다.
   - 상세 문법·예시는 [시각화 치트시트](../../../.agents/guides/visual-cheatsheet.md)를 먼저 참고한다.
3. **렌더링과 실물 검수**
   - `PNG` 이미지로 렌더링해 **직접 열어** 한글 깨짐, 라벨 겹침, 화살표 방향 오류, 민감 정보 노출 여부를 눈으로 확인한다.
   - 깨진 곳이 있으면 코드 수정 후 재렌더링(`v2`)해 다시 확인한다.
4. **전달**
   - 모바일에서 바로 볼 수 있는 **PNG**와 데스크톱에서 편집·확대 가능한 **`mermaid.live` 링크**를 **둘 다** 제공한다.
   - 문서 반영 승인이 난 경우에만 대상 마크다운에 넣고 저장소 링크·비밀값 검사를 통과시킨다.

## 완료 확인

- PNG를 직접 열어 가독성과 방향 표기 오류 0건을 확인했다.
- 실 이메일·도메인·ID·토큰이 다이어그램 코드와 이미지에 없다.
- PNG와 `mermaid.live` 링크가 모두 포함돼 있다.
