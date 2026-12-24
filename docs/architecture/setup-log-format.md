# 로그 공통화 설계 (초안)

2026-12-24 결정: 사람용·에이전트용 로그를 두 벌 저장하지 않는다. 파일 원본은 `logfmt` 1개로 두고, 사람용 표시는 콘솔·요약 표·뷰어 변환이 맡는다. `JSON Lines` 원본은 채택하지 않는다.

## 쉬운 설명

이 절은 개발을 모르는 사람도 이 설계가 무슨 뜻인지 이해할 수 있게 쓴 설명입니다. 뒤의 절이 실제 규격이고, 이 절은 그 규격을 일상 말로 풀어 쓴 것입니다.

### 로그가 무엇인가

로그는 프로그램이 일하면서 남기는 기록입니다. 설치가 어디서 실패했는지, 어떤 단계가 이미 끝나 있어 건너뛰었는지 같은 것을 나중에 확인할 수 있게 적어 두는 일지라고 보면 됩니다.

### 왜 기록 방식이 두 가지로 갈리는가

기록을 읽는 쪽이 둘입니다.

- 사람: 설치 화면을 보면서 "지금 뭐 하는 중인지, 끝났는지, 실패했는지"를 바로 알아야 합니다. 그래서 `[OK]`, `[SKIP]`, `[FAIL]`처럼 눈에 띄는 표시와 요약 표가 편합니다.
- 에이전트(AI): 실패한 설치 기록을 받아서 원인을 분석합니다. 사람용 문장만 있으면 "어느 모듈이, 몇 초 걸려, 왜 실패했는지"를 문장 속에서 찾아내야 합니다. 항목별로 칸이 나뉜 기록이면 바로 뽑아낼 수 있습니다.

### 왜 기록을 두 벌로 저장하지 않는가

사람용 기록과 에이전트용 기록을 따로 저장하면, 같은 사건을 두 곳에 적는 셈이라 한쪽만 남거나 서로 내용이 어긋날 수 있습니다. 그래서 원본 기록은 한 벌만 저장하고, 사람이 읽는 모습은 그 원본을 변환해서 보여 줍니다. 원본 영수증을 한 장 보관하고, 필요할 때 번역본을 찍어 내는 것과 같습니다.

원본 기록의 형식 이름이 `logfmt`입니다. 한 줄에 `항목=값`을 공백으로 이어 붙인 형태입니다.

```text
시각=... 수준=정보 모듈=setup-git 결과=건너뜀 걸린시간=1초
```

실제로는 영어로 적지만 뜻은 위와 같습니다. 사람도 이 줄을 읽을 수는 있고, 에이전트는 항목별로 바로 나눠 분석할 수 있습니다. 그래서 두 쪽 모두에게 쓸 만한 중간 형태입니다.

### 왜 언어마다 작은 도구를 따로 두는가

설치 프로그램은 Windows에서는 PowerShell, 리눅스·맥에서는 bash라는 서로 다른 언어로 돌아갑니다. 한 가지 도구 파일을 모든 곳에서 같이 쓸 수가 없습니다. 그래서 "기록 양식"은 하나로 정하고, 그 양식대로 찍어 주는 작은 도장만 언어마다 하나씩 둡니다. 양식이 같으니 기록은 어디서 찍혀도 같은 모습입니다.

설치 초기에는 아직 아무것도 깔려 있지 않은 상태라, 기록 도구가 다른 프로그램 설치를 전제하면 안 됩니다. 그래서 셋업용 도장은 각 언어가 원래 갖고 있는 기능만으로 만듭니다.

### 무엇을 기록하고 무엇을 기록하지 않는가

설치 단계 하나하나의 내부에서 나오는 잡다한 출력까지 전부 양식에 맞추지는 않습니다. 그건 사람이 화면에서 보는 용도로 그대로 둡니다. 양식에 맞춰 기록하는 것은 "단계 시작", "단계 종료와 결과", "전체 요약"처럼 나중에 분석할 때 꼭 필요한 경계 지점뿐입니다. 건물 출입 기록부에 들어오고 나간 시각만 적고, 건물 안에서 한 일까지 적지 않는 것과 같습니다.

### 따옴표 처리가 왜 필요한가

기록 한 줄은 공백으로 항목을 나눕니다. 그런데 실패 사유 같은 문장에는 공백이 들어갑니다. 그대로 적으면 어디까지가 한 항목인지 알 수 없어집니다. 그래서 공백이 든 값은 따옴표로 감싸고, 값 안에 따옴표 자체가 있으면 표시를 붙여 구분합니다. 지금은 이 처리가 빠져 있어, 사유 문장에 따옴표가 들어가면 에이전트 분석이 깨질 수 있습니다. 이 설계에서 고치는 것 중 하나입니다.

### 다른 프로그램을 만들 때도 그대로 쓰고 싶다

이 기록 양식과 도장은 `silent_sdk` 전용으로 만들지 않습니다. 나중에 다른 프로그램을 만들 때도 같은 양식과 도장을 가져다 쓸 수 있게, 프로그램 이름만 바꿔 끼우는 형태로 만듭니다. 화면 표시의 첫 대괄호 자리가 그 프로그램 이름 자리입니다. 다른 프로그램에서는 `[그 프로그램 이름][모듈]`로 찍힙니다.

### 같은 기록이 나오는지 어떻게 확인하는가

같은 문장을 세 언어의 도장으로 각각 찍어 보고, 세 줄이 똑같은지 비교하는 검사를 둡니다. 이 검사가 있으면 한쪽 도장만 양식에서 어긋나는 일을 바로 잡을 수 있습니다.

## 1. 현재 상태 (2026-12-24 desktop 정본 조사, HEAD `06a6d9f`)

- bash: `devices/_shared/lib.sh`에 `logfmt`, `log_step_start`, `log_step_finish`, `log_summary_line`, `log_setup_summary`가 있다. `devices/_shared/run_modules.sh`는 `lib.sh`를 `source`하지 않고 `logfmt`를 중복 정의한다.
- PowerShell: `devices/_shared/lib-log.ps1`에 `Write-Logfmt`, `Start-SetupLog`, `Invoke-Step`, `Write-SetupSummary`가 있고 진입점 4개(desktop·generic-windows·thinkpad-s2-2g·titan-s260)가 쓴다. 사람용 transcript와 `logfmt` 줄이 같은 `setup.log`에 섞여 있고, 에이전트는 `level=` 줄만 뽑아 분석한다.
- Python: `devices/silent-oracle-1/projects/a1-capacity-alert/check_a1_capacity.py`가 자체 `log()`로 `logfmt`를 찍고 `msg`는 `json.dumps`로 감싼다. `tools/bank-statement-ocr`는 표준 `logging`을 쓴다.
- 그 밖의 도구도 자체 구현이 있다. 예: `tools/agent-auto-resume/poll-worker.ps1`.
- 이스케이프가 없다. bash·PowerShell 모두 값 안의 `"`·`\`·개행을 처리하지 않아, 공백이나 따옴표가 든 `reason`·오류 문장이 파싱을 깨뜨릴 수 있다.
- 모듈 내부 출력은 자유 형식이다. `Write-Host`를 쓰는 `.ps1`이 125개, `echo`를 쓰는 스크립트가 130개다. 전부 바꾸지 않는다.
- 기존 초안 `docs/architecture/setup-log-format.md`는 bash 셋업만 다룬다. 수준도 `info`·`warn`·`error` 3개로 적혀 있어, 규칙 문서 `.agents/rules/coding-and-logging.md`의 4개(`debug` 포함)와 어긋난다.

## 2. 원칙

- 구조화 대상은 경계 로그만이다. 모듈 시작·종료, 전체 요약, 도구 실행 사건이 대상이고, 모듈 내부 출력은 사람용 transcript에 그대로 남는다.
- 한 번 호출하면 콘솔 사람용 표시와 파일 `logfmt` 줄이 함께 나간다.
- 셋업용 구현은 셸 내장 기능만 쓴다. 최소 설치 상태에서도 돌아야 하므로 Python·`jq` 같은 설치물을 전제하지 않는다.
- 공통인 것은 규격이고, 구현은 언어별로 얇게 둔다. bash·PowerShell·Python 3개다.
- 라이브러리를 못 찾으면 셋업은 멈추지 않고 콘솔 출력만으로 계속하되, 로그 파일이 없다는 경고를 첫 줄에 남긴다.

## 3. 파일 로그 규격 (`logfmt`)

키 순서는 `ts`, `level`, `msg`, `host`로 시작하고 뒤에 필요한 키를 붙인다.

```text
ts=2026-12-24T20:06:52+09:00 level=info msg="Step finished" host=silent-desktop module=setup-git result=SKIP seconds=1 reason="already installed"
ts=2026-12-24T20:06:53+09:00 level=error msg="Setup summary" host=silent-desktop total=12 ok=9 skipped=2 failed=1
```

| 필드 | 규칙 |
| --- | --- |
| `ts` | ISO 8601, 시간대 포함. 예: `2026-12-24T20:06:52+09:00` |
| `level` | `debug`·`info`·`warn`·`error` 4개만 쓴다 |
| `msg` | 영어 한 줄. 무엇을 했고 결과가 어떤지 대상 이름·값과 함께 쓴다. 비밀값 금지 |
| `host` | 호스트명. 영문 소문자·숫자·하이픈만 쓴다. Windows `COMPUTERNAME`이 대문자면 소문자로 바꿔 기록한다 |
| `module` | 셋업 단계 이름. 도구 로그는 `module` 대신 도구 이름을 같은 키에 넣는다 |
| `result` | `OK`·`SKIP`·`FAIL`. 세부 종료 코드는 `exit_code=`로 분리한다 |
| `seconds` | 단계 소요 시간, 정수 초. 기존 키를 그대로 쓴다 |
| `reason` | 결과 사유. 없을 때는 키 자체를 생략한다 |
| 요약 키 | `total`, `ok`, `skipped`, `failed` |
| 중첩 데이터 | 필요한 필드 하나만 JSON 문자열로 넣는다. 예: `detail="{\"code\":3}"` |

### 3.1 이스케이프 규칙

- 값이 비었거나 공백(스페이스·탭·개행·CR)·`=`·`"`·`\`를 포함하면 큰따옴표로 감싼다. NBSP 같은 유니코드 공백은 감싸지 않는다. 탭·개행·CR 말고 다른 제어문자는 터미널 이스케이프 오염을 막기 위해 지운다.
- 감싼 값 안에서는 `\`를 `\\`로, `"`를 `\"`로, 개행을 `\n`으로, 캐리지 리턴을 `\r`로, 탭을 `\t`로 바꾼다.
- 그 밖의 값은 감싸지 않는다. 예: `result=SKIP`, `seconds=1`

## 4. 콘솔 표시 규격 (사람용)

콘솔 한 줄은 `datetime > 관련 모듈 > 메시지` 순서로 고정한다. 셋업과 도구가 같은 모양을 쓴다.

```text
YYYY-MM-DD HH:MM:SS.mmm [<app>][<module>] <msg>
```

`<app>`은 앱 이름 설정값이다. 아래 예시는 앱 이름이 `silent_sdk`인 경우다.

- 셋업 모듈 시작·종료:
  ```text
  2026-12-24 20:06:52.123 [silent_sdk][setup-git] started
  2026-12-24 20:06:53.456 [silent_sdk][setup-git] SKIP (1s) - already installed
  2026-12-24 20:06:53.460 [silent_sdk][setup-docker] started
  2026-12-24 20:07:05.789 [silent_sdk][setup-docker] OK (12s)
  ```
- 전체 셋업 요약은 같은 형식의 제목 줄 뒤에 표가 이어진다. 표는 `모듈명 | 결과 | 소요시간 | 사유` 순서로 고정한다.
  ```text
  2026-12-24 20:07:05.790 [silent_sdk][setup] summary total=3 ok=1 skipped=1 failed=1
  setup-git                SKIP            (1s)   already installed
  setup-docker             OK              (12s)
  setup-wifi               FAIL (exit 1)   (31s)  no IPv4 address
  ```
  요약 끝에는 호스트명과 IPv4 주소를 출력한다. 기존 Windows 동작을 bash에도 맞춘다.
- 도구 콘솔도 같은 모양이다. 셋업과 도구 모두 밀리초까지 적는다: `YYYY-MM-DD HH:MM:SS.mmm [<app>][<tool_name>] <msg>`
- 사람이 읽는 파일 표시(`2026-12-23 17:14:08.380 [info] {{msg}}` 형태)는 뷰어·분석기가 `logfmt` 원본을 변환해 만든다. 이번 범위에서는 만들지 않는다.

## 5. 언어별 구현

- bash: `devices/_shared/lib.sh`가 원본이다. `logfmt_escape()`를 추가하고, `run_modules.sh`의 중복 `logfmt`를 지워 `lib.sh`를 `source`하게 한다. 밀리초는 GNU `date`의 `%3N`을 쓰되, macOS 기본 `date`는 이를 지원하지 않으므로 그 경우 `.000`으로 채우는 분기를 둔다.
- PowerShell: `lib-log.ps1`을 `devices/_shared/`로 옮겨 bash와 같은 자리에 둔다. 진입점 4개의 경로를 함께 고친다. `Write-Logfmt`에 이스케이프를 넣는다.
- Python: 표준 라이브러리만 쓰는 작은 `log()`를 도구마다 복사해 넣는다. 패키지 설치는 하지 않는다. 복사본이 규격과 어긋나는지는 골든 테스트로 잡는다.
- API 이름은 기존 것을 유지한다. bash `logfmt`·`log_step_start`·`log_step_finish`, PowerShell `Write-Logfmt`·`Invoke-Step`·`Write-SetupSummary`, Python `log(level, msg, **fields)`.
- 배치: 원본을 `tools` 아래 `silent-log` 폴더에 두고 셋업이 직접 참조할지, `devices/_shared/`에 복사본을 두고 해시 대조로 맞출지는 구현 계획에서 정한다. 셋업 진입점마다 상대경로 깊이가 달라 직접 참조가 지저분해질 수 있다.

## 6. 검증

- 골든 테스트: 같은 입력(공백·따옴표·백슬래시·개행·빈 값·한글 포함)에 대해 bash·PowerShell·Python이 `ts`·`host`를 빼고 같은 줄을 내는지 검사한다.
- 실기 검증: Windows 진입점 1개와 bash 진입점 1개를 실제로 돌려 `setup.log`에서 `level=` 줄만 뽑아 파싱되는지 확인한다.
- 기존 셋업 로그 전송(`send_setup_log.sh`, `send-setup-log.ps1`)이 같은 파일을 그대로 보내는지 확인한다. 파일 형식이 바뀌지 않으므로 전송 쪽 변경은 없어야 한다.

## 7. 적용 순서

1. bash `logfmt_escape()` 추가, `run_modules.sh` 중복 제거.
2. PowerShell `Write-Logfmt` 이스케이프 추가, `lib-log.ps1`을 `devices/_shared/`로 이동.
3. 골든 테스트 추가.
4. Python 복사본(a1-capacity-alert부터)을 규격에 맞춤.
5. 개별 모듈은 리팩토링·버그 수정 시점에 경계 로그만 점진적으로 이전. 모듈 내부 출력 125개 파일은 건드리지 않는다.

각 단계는 기능별 커밋으로 나누고, 커밋 지시가 있을 때만 커밋한다.

## 8. `silent_sdk` 밖 재사용

이 라이브러리와 양식은 `silent_sdk` 전용이 아니다. 다른 프로그램을 만들 때도 그대로 가져다 쓴다.

- 콘솔 형식의 `[<app>]`은 앱 이름 자리다. 라이브러리는 앱 이름을 설정으로 받고, `silent_sdk`에서는 `silent_sdk`로, 다른 프로그램에서는 그 프로그램 이름으로 찍는다.
- 라이브러리 코드는 `silent_sdk` 내부 경로·환경변수·전역 상태에 의존하지 않는다. 설정은 앱 이름, 로그 파일 경로, 콘솔 출력 여부, 최소 수준 4가지로 한정한다.
- 언어마다 파일 하나로 가져다 쓸 수 있게 한다. Python은 `.py` 파일 하나, PowerShell은 `.psm1` 모듈 하나, bash는 `source`할 `.sh` 파일 하나다. 패키지 저장소 배포는 하지 않고, 복사해 넣는 방식(vendoring)을 기본으로 한다. 복사본이 원본과 어긋나는지는 골든 테스트로 잡는다.
- 원본은 `tools` 아래 `silent-log` 폴더에 둔다. 자체 `README`와 사용 예시, 골든 테스트를 함께 둔다. `silent_sdk` 셋업이 이 원본을 그대로 쓰는 첫 사용처가 된다.
- 필드 규격 중 `result`·`seconds`·요약 키는 셋업용 선택 필드다. 일반 프로그램은 `ts`·`level`·`msg`·`host`·`module`만으로 쓴다.
- 버전은 `CalVer`를 쓰고, 라이브러리 파일 첫머리에 버전과 원본 주소를 적는다. 복사본을 나중에 봐도 어디서 왔고 얼마나 낡았는지 알 수 있게 한다.
