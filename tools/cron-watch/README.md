# cron-watch

Ubuntu 상시 장비(`silent-oracle-1`, `silent-gcp-1` 등)에서 외부 패키지 없이 `cron`으로 돌리는 경량 감시 스크립트다.
`state.json`에 마지막 상태를 저장해 **상태가 바뀔 때만(`ok ↔ alert`)** 출력·Discord 알림을 보낸다.

## 감시 항목

- **HTTP(S) 생존 감시 (`http_checks`)**: `pickle-remote-bridge`, `AgentPeerChat` 등 URL 응답 코드 확인
- **디스크 사용률 (`disk_checks`)**: 지정 경로 사용률 임계치 초과 감지 (예시: `/` 85%)
- **메모리 사용률 (`memory_checks`)**: `/proc/meminfo` 기준 `MemAvailable` 역산 (예시: 90%)
- **SSL 인증서 만료 (`ssl_checks`)**: TLS 인증서 `notAfter` 남은 일수 감지 (예시: 14일 미만)

## 주요 파일

| 파일 | 역할 |
| --- | --- |
| `watch.py` | 상태 전이 기반 감시 본체 (`--dry-run` 지원, Python 3 표준 라이브러리만 사용) |
| `config.example.json` | 감시 대상·임계치·Discord 알림 예시 설정 (비밀값 미포함) |
| `install-cron.sh` | `*/5 * * * *` crontab 멱등 등록·해제 (`--dry-run`, `--remove`) |
| `tests/test_watch.py` | 상태 전이·메모리 파싱·메시지 포맷 단위 테스트 |

## 사용법

```bash
cd ~/silent_sdk/tools/cron-watch
cp config.example.json config.json
python3 watch.py --config config.json --dry-run
chmod +x install-cron.sh && ./install-cron.sh
```

Discord 알림을 켜려면 `config.json`의 `discord.enabled`를 `true`로 바꾸고 `DISCORD_WATCH_TOKEN` 환경변수를 cron 환경에 주입한다.
`config.json`, `state.json`, `cron-watch.log`는 실행 산출물이므로 git에 넣지 않는다.

## 단위 테스트

```bash
python3 -m unittest discover -s tools/cron-watch/tests -v
```
