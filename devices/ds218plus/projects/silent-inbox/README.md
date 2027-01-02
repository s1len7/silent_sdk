# silent-inbox (비밀 톡방·셋업 로그 수신)

- 목적: NAS에서 도는 작은 파이썬 서버 하나로, 셋업 안 된 장비에서 로그인 없이 메시지와 로그를 받는 창구
  - 비밀 톡방: 인증 앱 숫자(TOTP)나 단축 주소로 접속해 메시지와 첨부 파일을 주고받음
  - 셋업 로그 수신: silent_sdk 전체 셋업이 실패하면 로그 묶음을 암호화해 자동으로 보냄 (설계: [docs/architecture/setup-log-reporting.md](../../../../docs/architecture/setup-log-reporting.md))
- 실행 위치: NAS `/volume1/homes/silent/silent-inbox/` (Docker 아님, DSM 부팅 작업이 `run.sh`를 실행)
- 포트: localhost 6874 전용. 외부 공개는 DSM 역방향 프록시 `silent-inbox`가 `inbox.<synology-ddns>.synology.me:6873` HTTPS를 localhost 6874로 넘김 (443은 Home Assistant가 사용 중)

## 구성 파일

| 파일 | 역할 |
| --- | --- |
| `server.py` | 서버 본체 (비밀 톡방, 로그 수신 `POST /api/log`, 상태 확인 `GET /healthz`) |
| `run.sh` | 감시 루프. 이미 떠 있으면 바로 종료하고, 서버가 죽으면 1s → 5s → 30s 백오프로 최대 3회 다시 띄운 뒤 멈추고 실패를 한 번 기록함. `server.log`는 1 MB × 3개 회전, 회전본 14일 삭제 |
| `decrypt-log.py` | 셋업 로그 복호화 도구. 저장소 원본은 [tools/decrypt-log](../../../../tools/decrypt-log/README.md), NAS 배포본은 이 폴더에 둠 (개인키 필요) |
| `check_log_arrivals.py` | VM에서 도는 도착 감시. NAS 도착 기록에서 새 건만 골라 assistant에게 알림 |
| `telegram-notify.env.example` | 텔레그램 알림 설정 형식 (값은 NAS의 `telegram-notify.env`에만 둠) |

## 실행

- 부팅 자동 실행: DSM 작업 스케줄러 부팅 작업 `silent-inbox`가 `run.sh`를 실행함
- 수동 실행: NAS에서 `sh /volume1/homes/silent/silent-inbox/run.sh` (이미 떠 있으면 아무 일도 안 함)
- 상태 확인: NAS에서 `curl http://127.0.0.1:6874/healthz`
- 환경 변수 `SECRET_CHAT_PORT`로 포트를 바꿀 수 있음 (기본 6874)

## 비밀 톡방

- 접속: 인증 앱 6자리 숫자(TOTP, 30초 주기·앞뒤 1주기 허용), 단축 주소(`/s/<코드>`), 토큰 링크 중 하나로 인증하면 1일짜리 쿠키가 발급됨
- 디버그 세션: 셋업 FAIL 시 장비가 일회용 코드를 만들어 `POST /api/session`(로그 토큰 필요)으로 등록하고 `/s/<코드>`로 숫자 입력 없이 들어감. 세션은 24시간 만료, 자기 세션 메시지만 보이며 명령은 보낼 수 없음. 세션 시작과 로그 도착 알림에 세션 번호가 붙음
- 공개 주소 wrapping: 브라우저에는 `silent-inbox.s1lentium.workers.dev`만 보이게 Cloudflare Worker가 프록시함 ([devices/cloudflare-worker/projects/silent-inbox-proxy](../../../cloudflare-worker/projects/silent-inbox-proxy/README.md))
- 메시지는 `messages.jsonl`, 첨부는 `uploads/`에 저장됨. `messages.jsonl`·`logs/arrivals.jsonl`은 공용 `silent-log` 상한(1 MB × 3개 보관, 회전본 14일)으로 회전함
- 숫자 오입력은 횟수 제한으로 잠김

## 셋업 로그 수신

- 수신: `POST /api/log`, 쓰기 전용 토큰(`X-Log-Token`) 필요. 보내는 쪽은 generic-windows의 `setup-log-shipper.ps1`
- 형식 검사: `silent-log-v3` 형식(옛 이름 `SILENTSDK-LOG-3`과 구형 1/2도 수신)(머리글, 감싼 키, IV, 암호문, HMAC 태그)과 크기 상한 5MB를 통과한 것만 저장함. 형식 오류 400, 과대 413, 속도 제한 429
- 저장: `logs/quarantine/`에 원자적으로 저장한 뒤 접수 응답(접수 코드와 SHA-256 해시)을 돌려줌. 같은 묶음 재전송은 중복으로 응답하고 다시 저장하지 않음
- 등급: `logs/quarantine`(격리) → `logs/confirmed`(확인) → `logs/read`(읽음). 격리 로그는 접수 코드로 확인되기 전에는 읽지 않음
- 복호화: `decrypt-log.py <파일.enc> <출력 폴더>` (HMAC 태그 검증 후 해제, 해제 총량 25MB와 파일 100개 상한, `..`와 절대경로 차단). 서버는 개인키를 읽지 않음
- 도착 기록: 메타만 `logs/arrivals.jsonl`에 남기고, VM 예약 작업 `setup-log-arrival-watch`가 5분 간격으로 `check_log_arrivals.py`를 돌려 assistant에게 알림 (최대 약 5분 지연, 중복 알림 없음)

### 보관 정책 (가비지 콜렉션)

- 격리 3일, 읽은 로그 30일이 지나면 삭제함. 확인됐지만 안 읽은 로그는 지우지 않음
- 전체 500MB 상한. 정리 후에도 넘으면 새 수신을 507로 거부하고 텔레그램으로 1시간에 한 번만 알림
- 하루 한 번 자동 정리하고, 수신할 때도 판정함

### 텔레그램 알림

- 도착하면 `[silent-nas][silent-inbox]` 제목으로 접수 코드, 장비(호스트와 로컬·접속 IP), 사용자, 시각을 줄 단위로 보냄
- 5분 쿨다운 동안 도착한 건은 모아 두었다가 요약 한 건으로 보냄 (공개 토큰 스팸으로 알림이 폭주하지 않게)
- 설정 파일이 없으면 알림 없이 동작함

## 비밀값 보관

아래 파일은 NAS 폴더에만 두고 git에 올리지 않음 (`.gitignore`로 막아 둠). 값이 없으면 서버가 처음 실행될 때 만들어 권한 600으로 둠.

| 파일 | 내용 |
| --- | --- |
| `token.txt` | 비밀 톡방 접속 토큰 |
| `totp-secret.txt` | 인증 앱 숫자(TOTP) 비밀키, 권한 600 |
| `code.txt` | 단축 주소 코드 |
| `log-token.txt` | 로그 수신 쓰기 전용 토큰 (보내는 쪽 스크립트에도 같은 값이 들어 있음) |
| `sessions.json` | 일회용 디버그 세션 목록 (코드 해시만 저장, 24시간 만료) |
| `log-private.pem` | 로그 복호화 개인키 (NAS 밖으로 내보내지 않음) |
| `telegram-notify.env` | 텔레그램 봇 토큰과 채팅 id (형식은 `telegram-notify.env.example`) |

메시지와 로그 데이터(`messages.jsonl`, `messages.jsonl.[0-9]*`, `uploads/`, `logs/`, `server.log`)도 git에 올리지 않음.

## 배포

저장소 파일을 NAS 폴더로 복사하고 서버를 다시 띄움. 비밀값 파일과 데이터는 건드리지 않음.

```bash
# 저장소를 받은 PC에서
scp devices/ds218plus/projects/silent-inbox/server.py \
    devices/ds218plus/projects/silent-inbox/run.sh \
    tools/decrypt-log/decrypt-log.py \
    silent-nas.local:/volume1/homes/silent/silent-inbox/
ssh silent-nas.local 'pkill -f "python3 server.py"; sleep 6; curl -s http://127.0.0.1:6874/healthz'
```

- `run.sh` 감시 루프가 죽은 서버를 5초 뒤 다시 띄우므로, 프로세스를 죽이는 것으로 재시작됨
- `check_log_arrivals.py`는 NAS가 아니라 VM `~/workspace/silent-inbox/`에 두고 예약 작업이 실행함
