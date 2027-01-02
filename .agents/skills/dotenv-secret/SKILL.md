---
name: dotenv-secret
description: .env 비밀값(ID·비밀번호·토큰·API 키)을 화면·로그·문서에 남기지 않고 읽어 써야 할 때 사용. scripts/dotenv.ps1·dotenv.sh를 불러 쓰고, 키 존재 확인이나 값을 변수에만 담아 요청에 쓰는 경우도 다룬다.
metadata:
  author: silent
  origin: custom
---

> 작성일: 2026-11-05 · 갱신일: 2027-01-03 · 기준 도구: Windows PowerShell 5.1 / PowerShell 7+(버전 미확인·환경 미설치), POSIX sh(dash)·mawk 1.3.4 · 검증 환경: Linux 컨테이너(dash·mawk 1.3.4로 `dotenv.sh` 확인, PowerShell 미실행)

# .env 비밀값 읽기

## 언제 쓰나
- 로그인·API 테스트처럼 저장된 자격증명이 필요한데, 값을 채팅·콘솔·로그에 남기면 안 될 때
- 사용자가 `.env`를 만들어 뒀고 키가 제대로 들어갔는지만 확인하고 싶을 때

## 저장소 정본과 연결

- **PowerShell 공용 로더**: `tools/bw-session/Get-SilentSecret.ps1`의 `Get-SilentSecret -Name <키>`는 OS 환경변수 → `bw-session` Bitwarden → `<repoRoot>/.env` 순으로 읽는다(기본 경로 `<repoRoot>/.env`). `.env` 한 파일만 볼 때는 `dotenv.ps1`, Bitwarden까지 함께 볼 때는 `Get-SilentSecret.ps1`을 쓴다.
- **Bitwarden 세션**: `tools/bw-session/bw-session.ps1`의 `Unlock-BwVault`·`Get-BwSession`으로 세션을 풀어 두면 `bw` 조회가 마스터 비밀번호 없이 된다([bw-session README](../../../tools/bw-session/README.md)).
- **Python**: `.env` 파일을 직접 열지 않고 프로세스 환경변수(`os.environ`)로 받는다. 로그는 `tools/silent-log/silent_log.py`의 `log(level, msg, **fields)`, 예외 요약은 `tools/silent-hub/core.py`가 재수출하는 `core.error_summary(exc)`(정본 `tools/silent-hub/core_errors.py`, 내부에서 `mask_chat_secrets`로 비밀값을 가림)를 쓴다. 현재 저장소 Python 코드에는 `.env`를 자동으로 읽는 공용 로더가 없다.

## 어느 파일을 쓰나

| 환경 | 불러오기 |
|---|---|
| Windows (PowerShell 5.1 / pwsh 7) | `. "<스킬 경로>\scripts\dotenv.ps1"` |
| Linux · macOS · WSL · Git Bash | `. "<스킬 경로>/scripts/dotenv.sh"` |

두 구현은 같은 규칙으로 파싱하고 같은 일을 한다.

| 하는 일 | PowerShell | POSIX shell |
|---|---|---|
| 값 하나 | `Get-DotEnvValue -Path <f> -Key <k> [-Required]` | `dotenv_get <f> <k>` |
| 키 목록 | `Get-DotEnvKeys -Path <f>` | `dotenv_keys <f>` |
| 키 검사 | `Test-DotEnvKey -Path <f> -Key @('A','B')` | `dotenv_check <f> A B` |
| 전체 맵 | `Get-DotEnvMap -Path <f>` | 없음(필요하면 `dotenv_get` 반복) |

반환/종료 코드: 값이 없으면 PowerShell은 `$null`(`-Required`면 예외), shell은 종료 코드 `1`과 빈 출력.

### PowerShell

```powershell
. "$env:USERPROFILE\silent_sdk\.agents\skills\dotenv-secret\scripts\dotenv.ps1"

$token = Get-DotEnvValue -Path ".env" -Key MY_API_TOKEN -Required
$other = Get-DotEnvValue -Path ".env" -Key MY_SERVICE_KEY

Get-DotEnvKeys -Path ".env"
(Test-DotEnvKey -Path ".env" -Key @('MY_API_TOKEN','MY_SERVICE_KEY')).Missing
```

### POSIX shell

```sh
. "$REPO/.agents/skills/dotenv-secret/scripts/dotenv.sh"

token=$(dotenv_get "$REPO/.env" MY_API_TOKEN)
other=$(dotenv_get "$REPO/.env" MY_SERVICE_KEY)

dotenv_keys "$REPO/.env"
dotenv_check "$REPO/.env" MY_API_TOKEN MY_SERVICE_KEY
```

`sorted` 대신 `sort -u`를 쓰므로 macOS·Linux 모두에서 동작한다. `awk`만 사용하고 GNU 전용 옵션은 쓰지 않는다.

## 지원하는 .env 형식
- `KEY=value`
- `#`로 시작하는 주석, 빈 줄
- `export KEY=value`
- 앞뒤 공백, 앞뒤 따옴표(`"`/`'`) 제거
- 값 안의 `=` 보존
- CRLF의 `\r` 제거

## 지킬 것
1. **값을 절대 출력하지 않는다.** `Write-Host`, `echo`, 로그, 예외 메시지, 문서 어디에도 넣지 않는다. 출력은 상태코드·헤더 **이름**·응답 **필드 이름**까지만.
2. **`read` 도구로 `.env`를 열지 않는다.** 대화 기록에 값이 남는다. 스크립트가 직접 읽는다.
3. 값을 출력해야 할 것 같으면 **존재 여부·길이·비교 결과(불리언)** 로 바꿔 출력한다.
4. 읽기 전에 커밋 대상이 아닌지 확인한다: `git check-ignore -v .env` (실제 `.env`는 저장소 루트이고 `Get-SilentSecret.ps1`의 기본 경로도 `<repoRoot>/.env`다)
5. 예외 메시지에 값이 섞이지 않게 `try/catch`에서 예외 종류와 상태코드만 출력한다.
6. **비밀값은 최소 노출 예외 없이 전량 차단한다.** `.env` 키 값은 앞 1~2자도 보여주지 않는다. 최소 노출 마스킹(예: `@ab***`)은 비밀값이 아닌 식별자에만 쓴다([verification-and-security.md §5](../../../.silent/rules/verification-and-security.md)).

## 함정 (실제로 겪은 것)
- **PowerShell 5.1은 BOM 없는 UTF-8 `.ps1`을 ANSI로 읽는다.** 한글 주석을 넣으면 파서 오류(`UnexpectedToken`)가 난다. 저장소 표준(`.editorconfig`·`.gitattributes`·pre-commit BOM 검사)대로 `.ps1`은 **UTF-8 BOM + CRLF**로 저장한다. ASCII만 쓰는 예외는 `irm | iex` 진입 스크립트뿐이다.
- **PowerShell 함수 안에서 `Write-Host` 대신 문자열을 그냥 출력하면 반환값에 섞인다.** `$session = New-Session`이 문자열 배열이 되어 이후 `-WebSession`에서 `ParameterBindingException`이 난다. 진행 로그는 `Write-Host`로, 반환은 `return`으로 분리한다.
- **`.sh`는 LF로 저장해야 한다.** Windows에서 편집하면 CRLF가 되어 `bash: \r: command not found`가 난다. `.gitattributes`에 `*.sh text eol=lf`가 있는지 확인한다.
- shell에서 `$(dotenv_get ...)`는 끝의 개행을 지운다. 값 끝 공백은 파서가 이미 제거하므로 문제되지 않는다.
- 값에 따옴표가 있으면 그대로 헤더/본문에 들어가 요청이 깨진다. 두 구현 모두 앞뒤 따옴표를 제거한다.
- PSCustomObject를 반환하는 함수는 `$x = f`로 받고 `$x.속성`으로 쓴다. 문자열 연결에 그대로 넣으면 `@{}`가 찍힌다.
