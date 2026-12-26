---
name: control-pickle-ui
description: desktop 피클 Windows 앱을 pickle-ui MCP(pickle_status·pickle_read·pickle_send)로 읽고 메시지를 보내는 절차. 피클에게 앱으로 직접 지시하거나 피클 대화·한도 상태를 확인할 때 사용.
---

# `control-pickle-ui`

피클은 릴레이를 거치지 않고 직접 Discord·Slack에 붙는 외부 에이전트다. 앱으로 직접 지시해야 할 때만 `tools/control-chat-ui/`(`profiles/pickle.json` 및 `backends/legacy_focus.ps1`)의 MCP 도구를 쓴다. 평소 소통은 Slack·Discord 통로를 우선한다.

## 1. 순서

1. `pickle_status`로 한도부터 확인한다. `quota_limited=true`면 보내지 않는다. 한도는 매일 04:00 KST에 충전되므로, 급하지 않으면 충전 뒤로 미루고 그 사실을 보고한다.
2. 보내기 전에 `pickle_read`로 최근 대화 맥락을 확인한다. 이미 같은 지시가 가 있으면 중복 전송하지 않는다.
3. `pickle_send`로 보내고, 결과 `sent=true`인지 확인한다. 실패하면 입력란에 남은 문구를 지웠는지 워커가 처리하므로, 재시도는 1회만 하고 그래도 안 되면 보고한다.
4. 답을 기다릴 때는 `pickle_read`를 간격을 두고 확인한다. 무한 폴링하지 않는다.

## 2. 금지·주의

- 사용자가 desktop을 쓰는 중에는 호출하지 않는다. 창 포커스를 뺏고 클립보드를 덮는다.
- 한도 소진 상태에서 반복 전송을 시도하지 않는다.
- 비밀값·개인정보를 피클 앱 메시지에 넣지 않는다.
- 전송 성공이 검증되지 않은 상태(2026-12-25 기준 입력·한도 판정까지만 검증)에서는, 보냈다고 단정하지 말고 `sent` 값을 근거로 보고한다.
