# Windows setup 모듈 작성

규칙은 루트·`devices/desktop`·`devices/generic-windows`의 AGENTS.md를 따른다. 이 문서는 그 규칙을 지키는 방법만 담는다.

## 템플릿

```powershell
# <한 줄 요약>. Run as admin.
# <단계 흐름: A -> B -> C>

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }

function Test-Installed { ... }
function Test-Configured { ... }

if ((Test-Installed) -and (Test-Configured)) {
    Write-Host '<Feature> is already set up, skipped'
    $global:SetupStepSkipped = $true
    return
}

# 설치는 설치가 빠졌을 때만 (설정만 빠졌으면 다시 설치하지 않음)
if (-not (Test-Installed)) { ... }
if (-not (Test-Configured)) { ... }
Write-Host '<Feature> setup done'
```

- generic-windows 모듈을 부르는 장비: `grep -rn "setup-<기능>.ps1" devices/*/setup.ps1`

## Windows PowerShell 5.1 함정

- 편집 도구가 LF로 저장하면 CRLF로 다시 맞춘다. 비ASCII(한글 등)가 들어간 `.ps1`은 **UTF-8 BOM(`$true`)**, ASCII-only `.ps1`은 UTF-8 no BOM(`$false`)으로 저장한다
  ```powershell
  $t = [IO.File]::ReadAllText($f, [Text.Encoding]::UTF8) -replace "`r?`n", "`r`n"
  [IO.File]::WriteAllText($f, $t, (New-Object Text.UTF8Encoding($true)))  # 한글 포함 시 $true
  ```
- 오래 걸리는 설치(`Start-Process -Wait`, `msiexec`, `Expand-Archive`)는 공용 헬퍼 `devices/_shared/lib-heartbeat.ps1`(`Wait-ProcessWithHeartbeat`, `Expand-ArchiveWithHeartbeat`)를 불러 진행 상태를 주기적으로 출력한다
- `$ErrorActionPreference = 'Stop'`에서는 외부 프로그램의 stderr 한 줄(경고 포함)이 종료 오류가 된다
  - 외부 명령을 감싼 함수 안에서만 `'Continue'`로 바꾸고, 실패는 `$LASTEXITCODE`로 판단한다
  - npm으로 설치된 `.ps1` 실행 파일(openclaw 등)과 `2>&1`, `2>$null` 모두 해당된다
- `.cmd` 실행 파일은 cmd를 거쳐 부르면 stderr가 오류로 바뀌지 않는다
  ```powershell
  $out = cmd /c "`"$path`" $arguments 2>&1"
  ```
- 파일 쓰기는 `[IO.File]::WriteAllText($path, $text, (New-Object Text.UTF8Encoding($false)))` (Set-Content는 ANSI, Out-File은 BOM)
- `ConvertTo-Json`은 `-Depth`를 충분히 준다 (기본 2)
- 빈 값·`$null`의 `.Count`·`.Length`·속성 접근은 실패한다. `if ($array -and $array.Count -gt 0)`, `if ($text) { $text.Length }`처럼 있는지 먼저 확인한다
- `try` 블록 안에서 `return`하지 않는다. 값을 변수에 담아 `try/catch` 밖에서 반환한다
- 배열은 `$array = @()`로 선언해 `+=`로 추가하고, 경로는 문자열을 잇지 말고 `Join-Path`로 만든다
- 비밀값을 받는 명령은 stdin으로 넘기고, 그 명령의 출력은 버린다 (값이 되풀이돼 찍힐 수 있음)

## 검증 절차

1. ASCII 확인: `@([IO.File]::ReadAllBytes($f) | Where-Object { $_ -gt 127 }).Count`가 0
2. 문법 확인: `[Management.Automation.Language.Parser]::ParseFile($f, [ref]$null, [ref]$errs)`의 `$errs.Count`가 0
3. PSScriptAnalyzer: 시스템에 설치하지 말고 `tmp/`에 받아 쓴다
   - `Invoke-WebRequest https://www.powershellgallery.com/api/v2/package/PSScriptAnalyzer -OutFile tmp\pssa.zip` 후 압축을 풀어 `Import-Module`
   - `PSAvoidUsingWriteHost`, `PSAvoidGlobalVars`(`$global:SetupStepSkipped`)는 저장소 관례라 무시
4. 이미 설정된 PC에서 실행 → SKIP과 `$global:SetupStepSkipped = True` 확인
5. 설정 하나만 일부러 빼고 실행 → 그 단계만 진행되는지 확인 (설치 단계가 다시 돌면 안 됨)
6. 처음 설치 경로는 프로그램을 지워야 시험할 수 있으므로, 못 한 경우 그 사실을 보고에 남긴다

## 전체 셋업 공통 동작 (AGENTS.md에서 이관)

- 스크립트는 기능별 모듈로 나누고, 진입점으로 모듈 전체를 한 번에 설치할 수도 있게 할 것
- 진입점은 실행할 모듈을 순서대로 직접 나열해서 실행할 것 (PowerShell: `Invoke-Step` 한 줄씩, bash: `modules` 목록), 와일드카드로 모아 실행하지 않음
- 진입점은 모듈 하나가 실패해도 다음 모듈을 계속 실행하고, 끝에 모듈별 결과(OK / SKIP / FAIL) 요약을 보여줄 것
- 로그는 저장소 `logs/<플랫폼>-<yyyyMMdd-HHmmss>/`에 남길 것 (전체 실행 기록 `setup.log`, 설치 프로그램 로그 `*-install.log`)
  - `logs/`는 `.gitkeep`만 git에 올리고 나머지는 무시함
- 모듈 전체를 한 번에 설치하다 오류가 나서 다시 실행하는 경우를 고려해, 모든 모듈은 맨 앞에서 이미 설정돼 있는지 확인하고 그렇다면 다운로드·설치 없이 SKIP으로 끝낼 것 (다시 실행하면 실패한 모듈만 다시 진행되게)
  - 일부만 돼 있으면 빠진 부분만 처리할 것
  - SKIP 알림 방식은 플랫폼 AGENTS.md를 따름 (PowerShell: `$global:SetupStepSkipped`, bash: 종료 코드 3)
- SKIP 판정은 실행 파일이 있는지만으로 하지 말고, PATH 등록과 실행 권한처럼 실제로 쓰는 데 필요한 조건까지 확인할 것. 조건이 빠졌으면 건너뛰지 말고 빠진 부분만 복구할 것
- 새 모듈을 만들 때는 같은 종류의 기존 모듈을 먼저 읽고 그 패턴(설치 확인, PATH 처리, 재실행 복구)을 따를 것
- 모듈을 만들 때는 대상 프로그램의 현재 설정값을 먼저 보고, 사용자가 수동으로 설정한 값(기본값과 다른 값)이 있는지 확인할 것. 수동 설정값이 있으면 자동화에 반영할지 검토하고, 반영하기로 한 값은 모듈이 보장하며 SKIP 판정 조건에도 넣을 것. 반영하지 않기로 한 값은 이유를 보고할 것
  - 검사 대상이 0개면 설정이 된 것으로 보지 말 것. 검증은 이미 설정된 장비에서 SKIP이 뜨는 것으로 끝내지 말고, 조건 하나를 일부러 깨뜨린 뒤 모듈 재실행으로 복구되는지까지 확인할 것
- 관리자 권한으로 설치하면 파일 소유자와 권한이 일반 사용자와 달라져 일반 사용자가 실행하지 못할 수 있음. 설치 뒤 일반 사용자가 실행할 수 있는지 확인하고, 필요하면 권한 부여까지 모듈이 책임질 것
- PATH를 바꾸는 모듈은 이미 켜진 프로그램에 변경이 닿지 않음을 안내 문구에 적을 것 (새 터미널 필요, 경우에 따라 부모 프로그램 재시작 필요)
- 사용자 입력이 필요한 모듈은 터미널이 없을 때 멈추지 않게 할 것. 되돌리기 쉽고 문서에 적힌 기본값이 있는 항목만 기본값을 쓰고, 계정·비밀번호·포트처럼 임의로 정하면 안 되는 값은 기본값을 만들지 말고 SKIP한 뒤 무엇이 빠졌는지 로그에 남길 것
- 장비 차이는 환경 차이와 정책 차이로 나눌 것
  - 환경 차이(관리자 권한, Windows 버전·빌드, 에디션, 아키텍처, 이미 설치·설정됐는지처럼 실행 시점에 직접 확인할 수 있는 것)는 모듈이 직접 확인해 알아서 분기할 것. 호출 쪽이 매개변수로 알려 주지 않음
  - 매개변수는 환경 확인으로 해결이 안 될 때만 쓸 것. 매개변수를 새로 만들 때는 왜 환경 확인으로 안 되는지 주석에 적을 것
  - hostname 같은 간접 신호로 장비를 추측하는 분기는 만들지 말 것
  - 어느 쪽으로 분기했는지는 로그에 남길 것 (로그만 봐도 어떤 방식으로 설치·설정됐는지 알 수 있게)
