---
name: windows-headless
description: 장비 작업(특히 Windows)을 사용자 화면·키보드 포커스를 방해하지 않고 창 없이 실행하거나, 상시 서비스·예약 작업·.bat/.ps1 래퍼를 작성·점검할 때 사용.
metadata:
  author: silent
  origin: custom
---

> 작성일: 2026-12-23 · 갱신일: 2027-01-03 · 기준 도구: Windows PowerShell 5.1(버전 미확인·환경 미설치), conhost.exe, Windows 작업 스케줄러, Python 3.12.16 · 검증 환경: Windows desktop 실기 절차, 이번 갱신은 문서 검토만

# 헤드리스·비방해 장비 작업 절차

원칙은 [device-and-setup.md §1](../../../.silent/rules/device-and-setup.md#1-장비-작업-방식)을 따른다. 이 문서는 구체적인 실행 방법·금지 패턴·예외 표식을 원문 그대로 담는다.

## 실행 방법 우선순위

1. 원격 실행은 SSH 세션 안에서만 할 것. 대화형 세션에서 powershell·cmd·python을 직접 띄우지 말 것
2. 재시작은 예약 작업으로만 할 것 (`Start-ScheduledTask`)
3. 백그라운드 실행은 `conhost.exe --headless`로만 할 것
4. `-WindowStyle Hidden`만으로는 부족함. 기본 터미널이 Windows Terminal이면 숨김으로 띄워도 창이 생김. `Start-Process`로 콘솔을 띄우는 코드, 예약 작업 액션이 powershell을 직접 가리키는 코드, `CREATE_NEW_CONSOLE`은 `.githooks/check-headless.sh`가 커밋과 CI에서 막음. 의도된 예외는 해당 줄이나 바로 윗줄에 `headless-ok: <이유>` 주석으로 표시할 것
5. `.bat`/`.cmd`에서 백그라운드 콘솔 프로그램을 분리 실행할 때는 `start "" conhost.exe --headless ...` 형식을 사용함 (`start` 바로 뒤 실행 대상이 `conhost(.exe) --headless`일 때만 `check-headless.sh` 패턴 5가 통과시킴. `start /b`는 배치 창 종료 시 자식이 함께 죽을 수 있음)
6. 에이전트(Junie, Cline 등 도구 실행마다 자식 프로세스를 만드는 프로그램)는 부모만 `conhost.exe --headless`로 숨겨서는 부족함. 자식 콘솔이 대화형 세션(세션 1)에 창으로 떴다 사라짐. 예약 작업 주체를 `LogonType S4U`로 두어 세션 0에서 실행할 것. 등록은 `tools/agent-headless/register-agent-task.ps1`을 쓰고, 기존 작업은 `Set-ScheduledTask -Principal (New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited)`로 바꿀 것. 로그인처럼 화면 입력이 필요한 작업은 예외로 대화형 세션을 유지할 것

## 상시 서비스·트레이 감시 등록

- 헤드리스로 상시 도는 서비스나 로그인 예약 작업을 새로 만들 때는 같은 작업에서 `tools/silent-hub/tray-config.json` 감시 목록(`services`)에도 추가할 것. 상시 서비스가 아닌 1회성·주기 실행 작업과 아직 가동하지 않는 브리지는 같은 파일의 `exemptTasks`·`exemptSources`에 이유와 함께 적을 것. `.githooks/check-tray-services.sh`가 커밋과 CI에서 누락을 막음

## 외부·서브에이전트 위임 및 사용자 입력

- 서브에이전트에게 장비 작업을 맡길 때도 지시에 위 실행 방식을 명시할 것. 위임 지시에는 헤드리스 항목을 필수 칸으로 두고, 보내기 전에 그 항목이 들어 있는지 대조해 없으면 보내지 말고 먼저 넣을 것
- 화면 확인이 목적인 실행은 예외로 다루되, 띄우기 전에 화면 확인 목적임을 보고하고, 확인이 끝나면 창을 정리하고 정리 결과를 보고할 것
- 검증하려면 창·포커스를 뺏어야 하면 임의로 띄우지 말고 미확인으로 남기고 사용자에게 화면 확인 여부를 물을 것
- 외부 에이전트(Junie, Cline, Freebuff, Pickle 등 어느 에이전트든)에게 일을 시킬 때도 예외 조건(사용자가 자리를 비운다고 한 경우 등)에 해당하지 않으면 모두 헤드리스로 돌릴 것. 지시 파일에 헤드리스 실행과 창·포커스 금지를 명시하고, 실행 자체도 창 없이 띄울 것 (2026-12-23 지시, 작성자 Muse)
- 사용자가 밤에 자리를 비우러 가거나, 자리를 비워 장비를 당분간 제어하지 않는다고 말한 경우에는 창을 띄우고 작업해서 나중에 진행 상황을 확인할 수 있게 할 것
- 사용자가 돌아온 것을 인지하면 다시 평소 방식으로 전환할 것
- 사용자 입력이 필요한 명령(비밀번호·로그인·y/n 확인·원격 `sudo` 등)은 어떤 상황에서도 `!` 형태로 주지 말 것 (에이전트 셸엔 tty가 없어 입력을 받지 못함). 입력 없이 되는지 먼저 확인하고(`ssh <장비> 'sudo -n true'` 등), 안 되면 사전 준비를 끝낸 뒤 **별도 터미널**용 한 줄 명령만 전달하고 끝나면 결과만 직접 확인할 것
