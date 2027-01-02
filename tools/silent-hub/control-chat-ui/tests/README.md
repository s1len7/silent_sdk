# tests

`control-chat-ui` 단위 테스트 12개(서버·프로필·Muse CLI 백엔드·STT·음성 파이프라인·캡션 계약·방 상태 계약·에이전트 별칭·웨이크워드 상수·워커 임시 파일 정리 등)다. `test_server_state_cleanup.py`는 워커 요청·결과·런처 임시 파일이 성공·타임아웃 후 지워지고 24시간 지난 파일이 정리되는지 검증한다.

```bash
python3 -m unittest discover -s tools/silent-hub/control-chat-ui/tests
```
