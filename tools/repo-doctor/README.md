# repo-doctor

저장소 문서·구조 어긋남과 셋업 모듈의 SKIP 판정 근거를 읽기 전용으로 검사하는 도구다. 장비 설정은 건드리지 않는다.

## doctor.py — 저장소 규칙 검사

저장소 문서와 구조가 규칙과 어긋난 곳을 읽기 전용으로 검사합니다.

```bash
python tools/repo-doctor/doctor.py
```

저장소 루트를 인자로 줄 수도 있습니다. Windows에서는 `py tools\repo-doctor\doctor.py`로 실행합니다.

### 검사 항목

- 루트 README 장비 표와 `devices/` 폴더 대조, 중복 섹션
- 장비별 README·AGENTS·CLAUDE·GEMINI 존재와 CLAUDE·GEMINI 동일 여부
- README 전체 구조(장비명, 사양표, `## 기능`, 전체 설치 명령 위치, 기능별 Setup·다시 실행 줄)
- 셋업 단계 목록과 문서별 순서 일치(README와 카테고리 `docs/*.md` 각각 안의 순서를 단계 순서와 대조), README에 없는 모듈
- 깨진 상대 링크, 깨진 글자, 줄바꿈(.sh는 LF, .ps1은 CRLF)

### 기준선

의도적인 상태(비활성화 모듈, 사양표 없는 장비 등)는 `doctor-baseline.txt`에 문제 문자열을 한 줄씩 적어 보고에서 제외합니다. 의도적 변경은 doctor 코드를 고치지 않고 기준선 한 줄로 넘깁니다.

## doctor.py --env — 1초 사전점검

훅 경로·저장소 경로 재정의·공통 env 키 유무·포트 겹침을 저장소를 훑지 않고 빠르게 읽기 전용으로 점검합니다.

```bash
python tools/repo-doctor/doctor.py --env
```

- `core.hooksPath`: `.githooks`면 OK, 다르거나 없으면 WARN과 설정 명령을 출력합니다.
- `SILENT_SDK_DIR`: 해석 순서는 환경변수 재정의 → `SUDO_USER`가 있으면 그 사용자 홈 아래 `silent_sdk`(`sudo`로 실행할 때 `/root` 대신) → `$HOME/silent_sdk`(`USERPROFILE\silent_sdk`)입니다. 경로·출처(`env override`/`sudo default`/`default`)를 보여 주고 폴더가 없으면 WARN을 냅니다.
- env 키: `OPEN_AGENT_RELAY_URL`·`OPEN_AGENT_RELAY_TOKEN`·`SILENT_INBOX_URL`·`SILENT_INBOX_TOKEN`과 루트 `.env.example`에 적힌 키를 프로세스 환경변수·루트 `.env`·`$SILENT_SDK_DIR/.env`에서 확인합니다. **값은 절대 출력하지 않고 `SET`/`MISSING`만** 표시합니다.
- 포트 겹침: `config/ports.md` 수신 포트 표에서 같은 포트·같은 장비(범위)·같은 프로토콜(TCP/UDP)이 두 번 이상 나오면 알립니다. `## 충돌·불일치` 절의 제목(`###`)에 포트가 적힌 충돌은 WARN, 제목에 없는 새 겹침은 ERROR이며 ERROR가 있으면 종료 코드가 1입니다(본문의 `file.ps1:53` 같은 출처 줄 번호는 포트로 보지 않습니다). 기존 기본 검사 모드에는 영향을 주지 않습니다.

## doctor.py --check-env-example — .env.example 누락 키 대조

코드가 읽는 env 키와 `*.env.example`에 적힌 키를 읽기 전용으로 대조해 누락 키를 알립니다. 누락이 있거나 읽을 수 없는 지원 파일이 있으면 종료 코드 1입니다.

```bash
python tools/repo-doctor/doctor.py --check-env-example
```

- Docker Compose 보간: 같은 폴더의 `.env.example`과 비교합니다. 기본값이 없는 필수 참조(`${VAR}`, `${VAR:?메시지}`)만 보고하고 `${VAR:-기본값}`은 제외합니다.
- Python·Node 코드: 기본값 없는 필수 읽기(`os.environ["K"]`, `os.getenv("K")`(기본값·`or` 폴백 없음), `process.env.K`)를 가장 가까운 상위 `.env.example`과 비교합니다. 루트 말고 상위 `.env.example`이 없는 파일은 비교하지 않습니다.
- PowerShell `Get-SilentSecret -Name 'KEY'`: 헬퍼 기본 조회 경로가 저장소 루트 `.env`이므로 루트 `.env.example`과 비교합니다.
- `.env.example`에서 `# KEY=`처럼 주석 처리한 키도 문서화된 키로 봅니다.

### 단위 테스트

```bash
python3 -m unittest discover -s tools/repo-doctor/tests
```

- `tools/repo-doctor/tests/`는 아직 `.github/workflows/static-checks.yml`의 `python-tests` 목록에 없어 CI에서 자동 실행되지 않습니다(워크플로 변경은 별도 PR).
- `--prune-tmp` 회귀 테스트는 CI에서 도는 루트 `tests/test_prune_tmp.py`에 있다.

## doctor.py --prune-tmp — tmp/ 7일 TTL 정리 (기본 비활성화·수동 실행)

`tmp/<작업명>/` 폴더가 7일 TTL을 넘겼는지 보고합니다. **기본값은 드라이런 리포트**라 아무것도 삭제하지 않고, `--apply`를 함께 줄 때만 실제로 삭제합니다. CI·훅·예약 작업에는 연결되어 있지 않은 수동 실행 전용입니다.

```bash
python3 tools/repo-doctor/doctor.py --prune-tmp                 # 7일 초과 대상 목록·크기·경과일만 출력 (삭제 없음)
python3 tools/repo-doctor/doctor.py --prune-tmp --apply         # 7일 초과 폴더만 실제 삭제
python3 tools/repo-doctor/doctor.py --prune-tmp --ttl-days 3    # TTL 일수 조정
```

- 폴더 나이: 폴더와 그 안 파일 중 가장 최근 수정 시각 기준(작업이 최근에 이어졌으면 보존). `--ttl-days` 기본 7일.
- 보호 경로(절대 삭제하지 않음): `tmp/reports/`, `tmp/logs/`, `.gitkeep` 같은 숨김 항목, `tmp/` 루트 자체.
- 심볼릭 링크 방어: `tmp/` 자체가 심볼릭 링크면 실행 거부(종료 코드 1), 심볼릭 링크 항목은 따라가지 않고 건너뛰며, 삭제 직전 `resolve().is_relative_to(tmp/)`로 경로 탈출을 재확인합니다.
- `--apply`에서 삭제 실패가 있으면 종료 코드 1입니다.

## skip_audit.py — 셋업 SKIP 판정 감사

셋업 모듈의 SKIP 판정 근거를 표로 뽑는 점검 도구입니다.

```powershell
py -3 tools/repo-doctor/skip_audit.py
```

실행 파일 존재, 레지스트리, 예약 작업, 서비스, 버전 비교 중 어느 신호도
없이 SKIP만 세우는 모듈을 "점검 필요"로 표시합니다.
