# tests

`remote-mcp` 단위 테스트 6개다 — 인증 다이제스트(`test_auth_digest.py`), MCP 계약 매트릭스(`test_contract_matrix.py`), `/health` 5필드 계약(`test_health_contract.py`), 포트 기본값(`test_port_defaults.py`), 설정 값 설정(`test_set_config_value.py`), compact 토큰 경량화(`test_token_compact.py`).

```bash
python3 -m unittest discover -s tools/silent-hub/remote-mcp/tests
```
