# tests

`bridge.py`의 메시지 파싱(`parse_messages`, `clean_body`)과 내구성(대량 `stderr` 드레인, 응답 없는 MCP 타임아웃, 종료 시 프로세스 정리, 재시작 백오프·상한) 단위 테스트다.

```bash
python3 -m unittest discover -s tools/silent-hub/agent-bridge/reason/tests
```
