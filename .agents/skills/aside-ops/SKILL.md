---
name: aside-ops
description: desktop Aside 브라우저 에이전트에게 가입·로그인·API 키 발급 같은 브라우저 작업을 맡길 때 사용. Aside 켜기, 프로필 확인, 작업 지시, 세션 재개, 크레딧 확인, 막힌 단계 보고까지의 실측 절차와 명령을 담는다. "Aside로 가입해", "Aside에 맡겨", "어사이드 파일럿" 지시에 사용.
metadata:
  author: silent
  origin: custom
  written: 2027-01-02
  aside_app_version: 2.0.2653.51
  aside_cli_version: 2.26.1224.1830
---

# Aside 운영 절차

작성일 2027-01-02, NVIDIA 가입 파일럿 실측 기준. 확인한 Aside 버전은 앱 2.0.2653.51, CLI 2.26.1224.1830이다. 버전이 바뀌면 명령·오류 문구가 달라질 수 있으니, 실행 전에 `aside.exe --version`과 앱 파일 버전으로 대조한다. 원칙은 루트 `AGENTS.md`를 따르고, 이 문서는 실행 순서와 명령만 담는다.

## 0. 착수 전

1. 다단계 실행이므로 [착수보고]를 먼저 보내고 장부와 보고 마커를 남긴다(Muse VM이면 장부는 `$HOME/workspace/open-reports.md`, 마커는 `$HOME/workspace/report-markers/`). 마커·감시 훅 규칙은 Muse 전용 규칙 "착수보고 후 실행"을 따른다.
2. Aside 창이 desktop 화면에 뜬다. 사용자가 desktop을 쓰는 중이면 시간대를 먼저 알린다.
3. 크레딧을 먼저 확인한다. 가입 작업 1건에 주간 크레딧 약 5%를 썼다(2027-01-02 실측, 97%→92%).

## 1. 경로 (하드코딩 금지, 환경 변수로 찾기)

앱·CLI 경로는 설치 위치가 장비마다 다를 수 있으므로 절대 경로를 박지 말고 후보를 순서대로 확인한다. 셋업 모듈 `devices/desktop/scripts/setup-aside.ps1`의 `Get-AsideExe`·`Get-AsideCli`와 같은 후보를 쓴다.

```powershell
$asideExe = @(
  (Join-Path $env:ProgramFiles 'Aside\Application\Aside.exe'),
  (Join-Path ${env:ProgramFiles(x86)} 'Aside\Application\Aside.exe'),
  (Join-Path $env:LOCALAPPDATA 'Programs\Aside\Aside.exe')
) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
$asideCli = Join-Path $env:LOCALAPPDATA 'Aside\CLI\current\aside.exe'
if (-not $asideExe) { throw 'Aside.exe not found in known locations' }
if (-not (Test-Path -LiteralPath $asideCli)) { throw 'aside CLI not found' }
```

- 셋업 모듈: `devices/desktop/scripts/setup-aside.ps1` (설치·analytics 끄기·Project 등록)
- 저장소 경로는 `$env:USERPROFILE\silent_sdk`를 기본으로 하고, 다르면 `SILENT_SDK_DIR` 환경 변수로 재정의한다.

## 2. Aside 켜기 (제일 많이 삽질하는 곳)

SSH 세션에서 CLI를 그냥 실행하면 앱이 안 뜬다. `Sign in first` 또는 `Aside didn't finish starting within 60s (http://127.0.0.1:21420/health never reported ready)` 오류가 난다. GUI 앱은 대화형 세션(세션 1)에서 띄워야 한다.

일회성 예약 작업으로 띄우고, 확인 뒤 작업을 지운다:

```powershell
$taskName = 'aside-launch-once'
# $asideExe는 §1 후보 확인으로 찾은 경로를 쓴다
$action = New-ScheduledTaskAction -Execute $asideExe
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $taskName -Action $action -Principal $principal -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName $taskName
# 확인: 프로세스 SessionId=1, health 200
Get-Process Aside | Select-Object Id,SessionId
Invoke-WebRequest -Uri 'http://127.0.0.1:21420/health' -UseBasicParsing
Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
```

VM에서 desktop으로 보낼 때는 `.ps1` 파일로 만들어 `scp`로 옮긴 뒤 실행한다. SSH stdin으로 한글 스크립트를 흘리면 깨진다. 스크립트 본문은 ASCII만 쓴다.

```bash
# <desktop-ssh-host>는 ~/.ssh/config에 등록된 desktop 별칭, <tmp-dir>는 로컬 임시 폴더
scp -o BatchMode=yes <tmp-dir>/aside-launch.ps1 <desktop-ssh-host>:aside-launch.ps1
ssh -o BatchMode=yes <desktop-ssh-host> 'powershell -NoProfile -ExecutionPolicy Bypass -File aside-launch.ps1' < /dev/null
```

## 3. 상태 확인

```powershell
& $asideCli usage
& $asideCli account list
& $asideCli host profiles
```

- `host profiles`에서 `connected`인 프로필만 쓸 수 있다. 기본 프로필(Profile 0)이 disconnected면 `profile ... is not connected to the daemon` 오류가 난다. connected 프로필 ID를 `--profile <ID>`로 지정한다.
- 계정 이메일이 출력에 섞여 나온다. 보고에 그대로 옮기지 말고 "본인 메일"로 가린다.

## 4. 작업 지시

프롬프트는 텍스트 파일로 만들어 옮기고, 실행 스크립트에서 읽어 넘긴다. 따옴표 지옥을 피하는 길이다.

```powershell
$prompt = Get-Content -Raw (Join-Path $env:USERPROFILE 'aside-task-prompt.txt')
& $asideCli --agent muse --profile '<connected-profile-id>' --title '<작업 제목>' --timeout 10m $prompt
Write-Output "aside-exit=$LASTEXITCODE"
```

프롬프트 필수 항목:

1. 맨 앞에 `[Muse]`를 붙인다(외부 전송 표시 규칙).
2. 무료 등급만, 결제·카드 입력 금지. 카드가 필요하면 그 단계에서 멈추고 보고.
3. 이메일 전용 로그인 화면이면 Aside 프로필에 로그인된 Google 계정 메일을 쓰게 한다. 메일 주소를 프롬프트에 직접 적지 않는다.
4. 비밀번호를 새로 만들면 Aside Vault에 저장하게 하고, 비밀번호를 답변에 출력하지 않게 한다.
5. 이메일 인증 코드·링크, 캡차, 휴대폰 인증, 인증 앱 보안 코드는 사람 단계다. 그 단계에서 멈추고 탭을 열어 둔 채 어디서 막혔는지 보고하게 한다. 메일함을 읽게 하지 않는다.
6. API 키를 발급하면 키 전체를 답변에 출력하지 않게 한다. 복사 버튼을 눌러 클립보드에 두고, 키 페이지를 열어 둔 채 발급 여부와 길이만 보고하게 한다. 키 이름 칸이 있으면 용도 이름(예: `OmniRoute`)을 넣게 한다.
7. 계정정보 저장 프롬프트(Aside Vault)가 떴는지, 저장했는지를 보고하게 한다. 지시 없이 저장하지 않는다.
8. 완료 단계 목록과 막힌 지점을 보고하게 한다.

## 5. 세션 재개

세션 ID는 실행 stderr의 `created new session: <ID>`에서 얻는다.

```powershell
& $asideCli --agent muse --title '<작업 제목> resume' --timeout 5m session resume <session-id> $prompt
```

- 재개할 때는 `--profile`을 붙이지 않는다. 붙이면 `An existing session keeps its browser profile. Omit --profile` 오류가 난다.
- 재개 프롬프트는 현재 탭 상태 확인부터 시킨다. 사람 단계가 여전히 대기 중이면 그 사실만 보고하고 멈추게 한다.

## 6. 마무리

1. `aside.exe usage`로 크레딧 소모를 다시 확인해 보고에 넣는다.
2. desktop 홈에 옮긴 임시 `.ps1`·프롬프트 파일을 지우고, 기동용 예약 작업이 남아 있지 않은지 확인한다.
3. 사용자 입력 대기 중이면 Aside 창과 해당 탭을 열어 두고, 그 사실을 보고한다. 마커는 대기 상태로 전환할 때 지운다(감시 훅 오탐 방지).
4. 키 발급까지 됐으면 등록·Vaultwarden 저장·실호출 검증은 맡긴 쪽이 이어서 하고, 키 값을 채팅·로그·문서에 남기지 않는다.
5. 장부를 갱신한다. 완료는 [최종보고]로만 닫는다.

## 7. 오류 대조표

| 오류 | 원인 | 조치 |
| --- | --- | --- |
| `Sign in first: run 'aside login'` | 앱이 안 떠 있음 | §2 대화형 세션 기동 |
| `didn't finish starting within 60s` | SSH 세션에서 GUI 기동 시도 | §2 예약 작업 기동 |
| `profile ... is not connected to the daemon` | 기본 프로필이 disconnected | `host profiles`에서 connected 프로필 지정 |
| `Omit --profile when continuing a session` | 재개에 `--profile` 붙임 | `--profile` 빼고 재개 |
| 인증 앱 보안 코드 단계에서 정지 | 기존 계정 2단계 인증, Aside Vault에 항목 없음 | 사람 입력 대기, 탭 열어 두고 보고 |

## 순회·정리 규칙 (2027-01-03 추가)

- 한 번에 한 사이트만 처리하고, 끝나면 결과·다음 대상·크레딧 잔량을 보고한 뒤 다음으로 넘어간다. 병렬 실행 금지.
- desktop 창이 뜨므로 사용자가 자리를 비운 시간에만 하거나, 시작 전에 시간대를 알리고 허락받는다.
- 키는 Aside Vault에 저장하지 않는다. 복사만 시키고, Vaultwarden(bw) 한 곳에만 저장한 뒤 이름·값 존재·길이를 확인한다.
- 사이트 작업이 끝나면 Aside 세션을 아카이브하고, 피드백(발급 여부·막힌 지점·크레딧)을 같은 턴에 보고한다.
- 인증 코드는 Vaultwarden TOTP를 `aside secret set`으로 넘겨 자동 입력한다. 사용자에게 수동 입력을 전제하지 않는다.
