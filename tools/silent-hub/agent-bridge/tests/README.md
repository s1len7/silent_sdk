# tests

agent-bridge 실행 엔진(`middleware.py`)·승인 절차(`approvals.py`)·ACP 어댑터와 내구성(`test_acp_durability.py`: stderr 드레인·타임아웃·레코드 정리·CLI 프로세스 트리 종료) 단위 테스트(`test_middleware.py`, `test_approvals.py`)다.

```bash
python3 -m unittest discover -s tools/silent-hub/agent-bridge/tests
```
