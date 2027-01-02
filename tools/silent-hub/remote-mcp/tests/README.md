# tests

`remote-mcp` 단위 테스트 8개다 — 인증 다이제스트(`test_auth_digest.py`), MCP 계약 매트릭스(`test_contract_matrix.py`), `/health` 5필드 계약(`test_health_contract.py`), 포트 기본값(`test_port_defaults.py`), 설정 값 설정(`test_set_config_value.py`), compact 토큰 경량화(`test_token_compact.py`), 경량 상태 프로브(`test_status_probe.py`), 감사 JSONL 회전(`test_audit_rotation.py`).

- `test_token_compact.py`·`test_contract_matrix.py`는 `compact`가 기본 ON이고 `verbose=true`·`compact=false` 옵트아웃만 원본 전체(`structuredContent`)를 돌려주는 계약, 공통 4,000자 꼬리 상한(`test-*`·`hub-status`·로그성 `stdout`·`stderr`·JSON 문자열 필드), `core` 그룹에 추가된 상태 도구 6개를 고정한다.
- `test_status_probe.py`는 실제 네트워크·`tailscale`·`muse-cli`·`git` 호출 없이 가짜 실행기·포트 프로브를 주입해 `batch-status`·`hub-status`(에러 로그 20줄·비밀값 마스킹)·`webhook-status`(405 헬스·reflog/FETCH_HEAD 마지막 pull)·`git-log-short`·`tailscale-status`(온라인·CGNAT IPv4만)·`ports-check`를 검증한다.
- `test_audit_rotation.py`는 `append_audit`이 공용 `silent-log` 상한(1 MB × 3개 보관, 회전본 14일)으로 `audit.jsonl`을 회전하며 새 항목을 잃지 않는지 검증한다.

```bash
python3 -m unittest discover -s tools/silent-hub/remote-mcp/tests
```
