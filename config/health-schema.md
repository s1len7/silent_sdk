# `/health` 공통 5필드 기준 계약

silent-hub의 상시 HTTP 서비스가 노출하는 `/health` 응답의 최소 공통 계약이다.
모든 서비스는 아래 5개 필드를 반드시 포함하고, 서비스별 기존 필드는 그대로 유지한다(하위 호환, 필드 삭제 금지).

## 기준 5필드

| 필드 | 타입 | 필수 | 뜻 |
| --- | --- | --- | --- |
| `ok` | boolean | 예 | 서비스가 요청을 처리할 수 있는 상태면 `true`. |
| `service` | string (비어 있지 않음) | 예 | 서비스 식별자(`remote-mcp`, `agent-bridge`, …). |
| `version` | string (비어 있지 않음) | 예 | 서비스/빌드 버전. 모르면 `"unknown"`. |
| `uptime_s` | integer ≥ 0 | 예 | 프로세스 시작 뒤 지난 초. |
| `degraded` | array\<string\> | 예 | 저하된 선택 기능·의존성 이름 목록. 정상이면 `[]`. |

- 응답은 HTTP 200과 JSON 객체다. 인증이 필요한 서비스라도 `/health`는 기존처럼 인증 없이 연다(비밀값·토큰은 넣지 않는다).
- 서비스별 추가 필드(`actions`, `models`, `max_concurrent` 등)는 허용하며, 기존 클라이언트가 읽는 필드를 빼거나 이름을 바꾸지 않는다.
- `ok`는 기준 필드이고 `degraded`는 비파괴 저하 표시다. 일부 기능이 저하돼도 요청을 처리할 수 있으면 `ok: true`와 `degraded: [...]`를 함께 보낼 수 있다.

## 공용 헬퍼

`tools/silent-hub/health_contract.py`가 기준 5필드를 만들고 검증한다(Python 표준 라이브러리만 사용).

```python
import health_contract

payload = health_contract.build_health(
    "my-service",
    version="1.0.0",
    started_at=STARTED_AT,          # time.monotonic() at process start
    extra={"existing_field": "kept"},  # 서비스별 추가 필드는 그대로 유지
)
# -> {"ok": True, "service": "my-service", "version": "1.0.0",
#     "uptime_s": 12, "degraded": [], "existing_field": "kept"}
```

- `build_health()`는 `extra`에 같은 이름이 있어도 기준 5필드를 계약대로 덮어쓴다.
- `validate_health_payload(payload)`는 계약 위반 목록을 돌려준다(위반 없으면 `[]`).

## 현황 인벤토리 (2027-01-01 기준)

| 서비스 | 경로 | 포트 | 현재 실제 필드 | 기준 5필드 상태 |
| --- | --- | ---: | --- | --- |
| `remote-mcp` (`tools/silent-hub/remote-mcp/server.py`) | `GET /health` | 8790 | `ok`·`actions`·`mcp` → `ok`·`service`·`version`·`uptime_s`·`degraded`·`actions`·`mcp` | **정합**(이번 변경으로 기준 필드 추가, 기존 `actions`·`mcp` 유지) |
| `agent-bridge` (`tools/silent-hub/agent-bridge/middleware_server.py`) | `GET /health`, `GET /v1/health` | 14674 | `ok`·`adapters`·`models`·`max_concurrent` → `ok`·`service`·`version`·`uptime_s`·`degraded`·`adapters`·`models`·`max_concurrent` | **정합**(이번 변경으로 기준 필드 추가, 기존 필드 유지) |
| `monitor-server.py` (`tools/silent-hub/monitor-server.py`) | `/health` 없음. `/api/status`가 대시보드 상태 제공 | 8777 | `/api/status`: `appName`·`version`(객체)·`services`·`sandbox`·`overview`·`ssh`·`at`·`authenticated` | **이탈**: `/health` 경로가 없고 `ok`·`uptime_s`·`degraded`가 없다. 살아 있는 클라이언트(웹 TUI·폰 모니터)가 여러 필드를 담은 `/api/status`에 의존하므로 이번에는 경로를 추가하지 않고 문서화만 한다 |
| `headless-duckapi` (`tools/headless-duckapi/server/api.js`, tools/silent-hub 밖) | `GET /`, `GET /health` | 14675 | `ok`·`service`("headless-duckapi")·`mode`·`uptime_s`·`endpoints`·`auth`·`persistence`·`strict_models` | **부분 정합/이탈**: `version`·`degraded` 없음. silent-hub 범위 밖이라 손대지 않음 |
| `silent-inbox` (`devices/ds218plus/projects/silent-inbox/server.py`) | `GET /healthz` | 6874 | 본문 텍스트 `ok` (JSON 아님) | **범위 밖/이탈**: NAS 프로젝트라 이번 계약 대상에서 제외 |

### 드리프트 요약

- `remote-mcp`·`agent-bridge`는 이번 변경으로 기준 5필드를 모두 채웠고, 기존 클라이언트용 필드는 하나도 제거하지 않았다.
- `monitor-server.py`는 `/health` 대신 `/api/status`만 있어 기준 계약 밖이다. 다만 `/api/status`의 첫 키 `version`은 `{"version", "commit", "label"}` 객체라 기준 `version` 문자열과 형태가 다르다는 점도 드리프트다.
- `monitor-server.py`에 `/health`를 새로 열려면 인증·응답 형태를 함께 정해야 하므로 별도 작업으로 남긴다. 현재 어떤 `/health` 클라이언트도 이 서버를 호출하지 않는다.
- `tools/headless-duckapi`는 `service`·`uptime_s`까지는 맞지만 `version`·`degraded`가 없다.

## 변경 이력

- 2027-01-01: `config/health-schema.md`와 `tools/silent-hub/health_contract.py` 추가. `remote-mcp`와 `agent-bridge` `/health`에 `service`·`version`·`uptime_s`·`degraded` 추가(기존 필드 유지).
