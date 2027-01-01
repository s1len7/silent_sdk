# a1-capacity-alert

Oracle Cloud A1 인스턴스 수용량을 확인하고 상태가 바뀔 때 알림을 보내는 스크립트(`check_a1_capacity.py`)와 공용 로그 복사본 `silent_log.py`, 테스트 `test_check_a1_capacity.py`다. `scripts/setup-a1-retry.sh`가 VM `~/a1-capacity-alert/`로 복사하고 5분 주기 크론을 등록한다([상위 README](../../README.md)).
