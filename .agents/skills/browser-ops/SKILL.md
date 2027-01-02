---
name: browser-ops
description: API·CLI가 없어 웹페이지를 직접 보며 조작해야 할 때 토큰·크레딧 비용 우선순위(Aside 위임 포함)로 도구를 고르고 프롬프트·폴백·승인을 다루는 절차.
metadata:
  author: silent
  origin: custom
---

> 작성일: 2027-01-02 · 기준 도구: Aside 앱 2.0.2653.51·CLI 2.26.1224.1830(aside-ops 실측), Windows-Skydive v0.2.3·reverse-api-engineer 0.20.0(저장소 셋업 고정값) · agent-browser·OpenCLI·Playwright MCP·Chrome DevTools MCP는 셋업이 `@latest`·최신 매니페스트로 설치해 저장소에 고정 버전이 없고 이 Linux 작업 환경에는 설치되어 있지 않아 실행 버전 미확인

# `browser-ops`

API·CLI가 없어 웹페이지를 직접 보며 조작해야 할 때, 메인 토큰과 별도 크레딧을 덜 쓰는 층부터 고르고 승인 경계·폴백을 지킨다.

## 1. 비용 우선순위 (토큰 + 별도 크레딧)

위 순위로 되면 아래 순위는 쓰지 않는다. 도구별 실제 토큰 수치는 아직 실측 벤치마크 전(`[미검증]`)이다. 층별 도구 선택 정본은 [screen-and-tools.md](../remote-control/references/screen-and-tools.md), Aside 쿼터 정본은 [agent-bridge.md](../../../docs/architecture/agent-bridge.md)·[agent-profiles.md](../../../docs/architecture/agent-profiles.md)다.

| 순위 | 방법 | 쓰는 경우 | 제약·비용 |
| --- | --- | --- | --- |
| 1 | API · CLI · 직접 HTTP | 공개 API·CLI·HTTP 요청으로 끝날 때 | 메인 토큰 최소, 브라우저를 열지 않는다 |
| 2 | 정적 HTML fetch + 필요한 텍스트만 추출 | JS 렌더·로그인이 불필요할 때 | 원문이 컨텍스트에 들어오므로 필요한 부분만 자른다 |
| 3 | **Aside 에이전트 위임** (`%LOCALAPPDATA%\Aside\CLI\current\aside.exe --agent muse "{prompt}"`) | 로그인된 브라우저 탐색을 통째로 맡길 때 | 메인 토큰 최소(요약만 수신). 무료 주 125크레딧(작은 작업 약 1%, 주간 리셋). 헤드리스 불가(desktop 로그인 세션 필요), 로컬 파일·셸 제약 큼, 앱 내부 승인은 Discord 버튼 대행 불가 |
| 4 | `agent-browser` | 접근성 스냅샷 + ref로 조작할 때 | 비로그인·격리 프로필·헤드리스 가능 |
| 5 | `OpenCLI Browser` (`opencli`) | 실제 Chrome 로그인 세션이 꼭 필요한데 Aside로 안 될 때 | 네트워크 API 요청을 1회 확인해 1순위로 내려갈 수 있으면 내려간다 |
| 6 | `Playwright MCP` | 격리 프로필로 재현·테스트할 때 | MCP 스키마 + 매 턴 트리 누적으로 토큰 높음 |
| 7 | `Chrome DevTools MCP` | 콘솔 오류·네트워크·성능을 디버깅할 때 | 디버깅 전용 |
| 8 | 스크린샷·비전 (`skydive` / computer-use) | 위 방법이 모두 안 될 때 | 최후 수단, 좌표 클릭은 승인 후 |

## 2. Aside 프롬프트 송수신 규약

- 호출 경로: 로컬 CLI(`aside.exe --agent muse "{prompt}"`, `prompt_mode: "arg"`, `output_format: "text"`) 또는 `agent-bridge`의 `aside` 프로필 경유.
- 보낼 때는 4줄로 짧고 명확하게 적는다.
  1. `대상`: URL 또는 화면
  2. `할 일`: 1건씩
  3. `경계`: 결제·삭제·제출·저장 직전 중지, 비밀값 평문 금지
  4. `반환`: `상태 / 핵심 결과 / 막힌 지점 / 승인 필요 여부` 5줄 이내 평문(HTML·장문 로그 금지)
- 제약: `prompt_mode: "arg"`라 긴 프롬프트·개행·특수문자는 주의한다. 앱 내부 승인 팝업은 대행할 수 없다([discord/README.md](../../../tools/silent-hub/agent-bridge/discord/README.md) 참조). stdin·파일 입력과 JSON 출력 지원 여부는 미확인이다.

## 3. 읽기 우선 · 승인 경계 · 막힘 폴백

- 읽기·스냅샷은 승인 없이 해도 된다. 클릭·키 입력·폼 제출·결제·전송은 지시자 승인 후에만 한다.
- `native click`이 안 먹거나 동적 UI에서 막히면(예: [doc_api_codyssey_test_results.md](../../../tools/codyssey/docs/doc_api_codyssey_test_results.md)):
  1. 요소 ref를 다시 조회한다.
  2. 콘솔·네트워크 요청을 관찰한다.
  3. 사람에게 직접 클릭을 인수인계한다.

## 4. 반복 작업 승격 & 마무리

- 2~3회 수준의 단발 작업은 승격하지 않는다. **주기적·대량 반복**이라 누적 브라우저 비용이 초기 탐색·분석 비용보다 클 때만 [tools/reverse-api-engineer](../../../tools/reverse-api-engineer/README.md)(현재 `dry-run`까지만 실측) 또는 스크립트화로 승격한다.
- 실제 쿠키·HAR은 저장소 밖(`~/.reverse-api/`)에만 두고 종료 후 `purge`한다.
- 완료 보고는 실제 화면·응답을 확인한 결과를 기준으로 한다. 확인하지 못한 것은 미확인으로 남긴다.

## 5. 검증 상태 (초판)

- 문서·규칙 정합성 초판 작성 완료. 실제 Aside 위임 호출과 도구별 토큰 비교 실측은 후속 테스트 대상(`[미검증]`).
