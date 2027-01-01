# config

저장소 공통 설정 파일을 두는 폴더다.

- `agent-aliases.json`: GUI 창 탐색에 쓰는 에이전트별 프로세스 이름과 한·영 창 제목 별칭의 정본. `tools/silent-hub/control-chat-ui/`(워커·카카오 백엔드)와 `devices/desktop/scripts/setup-sandbox.ps1`이 읽는다. 실제로 확인된 이름만 등록하고, 레지스트리에 없는 이름은 매칭하지 않는다.
- [ports.md](ports.md): `tools/`와 `devices/`가 직접 열거나 노출하는 수신 포트와 충돌·불일치의 정본. 포트를 새로 쓰거나 바꾸기 전에 확인한다.
- [health-schema.md](health-schema.md): 상시 HTTP 서비스의 `/health` 공통 5필드(`ok`·`service`·`version`·`uptime_s`·`degraded`) 계약과 서비스별 현황 인벤토리.

> 비밀번호·API 키·토큰 같은 비밀값은 절대 커밋하지 않는다.
