# 로그 포맷 통일안 (초안)

`silent_sdk`의 bash 셋업 모듈(`devices/_shared/lib.sh`, `devices/_shared/run_modules.sh`)에서 사람용 출력과 기계용 `logfmt` 파일 로그의 형식을 맞추기 위한 제안입니다.
기존 원칙대로 **공용 로깅 함수에 형식 함수를 두고, 모듈을 수정할 때마다 점진적으로 이전**합니다.

## 현재 상태와 차이

- `devices/_shared/lib.sh`에 이미 `logfmt`, `log_step_start`, `log_step_finish`, `log_summary_line`, `log_setup_summary`가 정의되어 있습니다.
- `devices/_shared/run_modules.sh`는 `lib.sh`를 `source`하지 않고 `logfmt`를 중복 정의하고 있으며, `log_step_start` / `log_step_finish` / `log_summary_line` / `log_setup_summary`를 아직 쓰지 않습니다.
- `logfmt`가 값 안의 `"`·`\`·개행을 이스케이프하지 않아, 공백이나 따옴표가 들어간 `reason` 값이 파싱을 깨뜨릴 수 있습니다.

## 통일 규격 (제안)

### 1. 모듈 출력 첫 줄 / 종료 줄 (사람용 콘솔)

- 시작:
  ```text
  === [<module>] started HH:MM:SS (host=<hostname> user=<user>)
  ```
- 종료:
  ```text
  === [<module>] <OK|SKIP|FAIL (exit N)> (<seconds>s)[ - <reason>]
  ```
- `reason`이 없으면 뒤 ` - <reason>`은 생략합니다.

### 2. 전체 셋업 요약 표 (사람용 콘솔)

`모듈명 | 결과 | 소요시간 | 사유` 순서로 고정합니다.

```text
=== Summary
setup_docker             OK              (12s)
setup_avahi              SKIP            (1s)   already running and enabled
setup_wifi               FAIL (exit 1)   (31s)  no IPv4 address
```

### 3. 파일 로그 (`logfmt`)

모든 줄은 `ts`, `level`, `msg`, `host` 순서로 시작하고 뒤에 모듈별 키=값을 붙입니다.

```text
ts=2026-12-23T09:00:00+09:00 level=info msg="Step started" host=pi4-display module=setup_docker user=root
ts=2026-12-23T09:00:12+09:00 level=info msg="Step finished" host=pi4-display module=setup_docker result=OK seconds=12
ts=2026-12-23T09:00:13+09:00 level=info msg="Step finished" host=pi4-display module=setup_avahi result=SKIP seconds=1 reason="already running and enabled"
ts=2026-12-23T09:00:44+09:00 level=error msg="Step finished" host=pi4-display module=setup_wifi result=FAIL exit_code=1 seconds=31 reason="no IPv4 address"
ts=2026-12-23T09:00:44+09:00 level=error msg="Setup summary" host=pi4-display total=3 skipped=1 failed=1
```

규칙:
- `level`: `info` | `warn` | `error`
- `result`: `OK` | `SKIP` | `FAIL` (세부 종료 코드는 `exit_code=` 키로 분리)
- 공백·따옴표·`\`·`=`가 포함된 값은 `logfmt_escape()`로 이스케이프 후 큰따옴표로 감쌉니다.

## 단계적 적용 순서

1. `devices/_shared/lib.sh`에 `logfmt_escape()` 추가 및 위 3종 형식 함수 보완.
2. `devices/_shared/run_modules.sh`의 중복 `logfmt` 제거 후 `lib.sh`의 형식 함수를 직접 호출하도록 정리.
3. 이후 개별 모듈은 리팩토링·버그 수정 시점에 `skip_done` 및 종료 메시지만 위 형식에 맞춰 이전.
