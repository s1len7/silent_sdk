# config

저장소 공통 설정 파일을 두는 폴더다.

- `agent-aliases.json`: GUI 창 탐색에 쓰는 에이전트별 프로세스 이름과 한·영 창 제목 별칭의 정본. `tools/silent-hub/control-chat-ui/`(워커·카카오 백엔드)와 `devices/desktop/scripts/setup-sandbox.ps1`이 읽는다. 실제로 확인된 이름만 등록하고, 레지스트리에 없는 이름은 매칭하지 않는다.
- [ports.md](ports.md): `tools/`와 `devices/`가 직접 열거나 노출하는 수신 포트와 충돌·불일치의 정본. 포트를 새로 쓰거나 바꿀 때 확인하는 문서다.
- [env.md](env.md): `tools/`와 `devices/`가 읽는 환경변수 키의 정본. 키 이름·용도·사용처·필수 여부·`.env.example` 문서화 여부만 적고 비밀값 값은 적지 않는다.
- [runners.md](runners.md): `tools/`와 `devices/`의 원샷 실행 래퍼·CLI·셋업 진입점 정본. 경로·OS·실행 예·멱등성(`SKIP_EXIT=3`)·로그 경로를 모은다.
- [health-schema.md](health-schema.md): 상시 HTTP 서비스의 `/health` 공통 5필드(`ok`·`service`·`version`·`uptime_s`·`degraded`) 계약과 서비스별 현황 인벤토리.
- [bots.md](bots.md): 저장소가 쓰는 봇(자동화 계정)의 이름·플랫폼·역할·비밀값 환경변수 이름·정본 위치. GitHub 자동화, 예정 전용 GitHub App 봇, Slack·Discord·Telegram·AgentPeerChat·Reason·카카오톡 봇.

> 비밀번호·API 키·토큰 같은 비밀값의 취급 기준은 [SECURITY.md](../SECURITY.md)와 [git-and-repo.md §5](../docs/agent/rules/git-and-repo.md#5-공개-저장소버전비밀값)에 있다.
