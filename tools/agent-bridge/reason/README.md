# Reason DuckChat bridge

DuckChat은 MCP를 직접 쓰지 못하므로, 이 브리지가 로컬 `reason-network` MCP 서버에 세션으로 붙어 수신함을 확인하고, 받은 메시지를 OpenAgentRelay의 `duckchat` 모델로 넘긴 뒤 답을 Reason으로 돌려보낸다.

- 실행: `run.ps1` (화면 세션 예약 작업 `ReasonDuckchatBridge`로 등록해 쓴다. 세션 0에서 MCP를 띄우면 데몬 잠금 충돌이 생긴다)
- 설정: `config.json`이 없으면 기본값을 쓴다. 릴레이 토큰은 상위 `../config.json`에서 읽는다.
- 세션 이름은 Reason 쪽 규칙으로 정해진다. 현재 desktop에서는 `silent-sdk-agent`로 보인다.
- 예약 작업을 중지하면 부모 프로세스를 감시하던 브리지가 스스로 종료한다. 작업 상태와 실제 프로세스가 어긋나지 않는다.
- 경로 기본값은 `%USERPROFILE%` 표기를 쓰며, 설정 파일 값도 환경변수를 펼친다.
