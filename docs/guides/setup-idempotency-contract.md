# 셋업 스크립트 멱등성 계약 (`--dry-run` · `SKIP`)

`devices/*/setup*` 셋업 스크립트가 지킬 최소 계약과, 현재 `devices/` 셋업 스크립트의 지원 현황을 읽기 전용으로 정리한 문서다. 기준일: 2027-01-02 (`main` @ `ac3fe338` 기준, Linux 장비 Tailscale 셋업 모듈 10개 반영).

## 1. 계약 (모듈 공통, 최소 4개)

1. **멱등 실행**: 설치·설정 전에 현재 상태를 확인한다.
   - 이미 다 되어 있으면 아무것도 바꾸지 않고 `SKIP`으로 끝낸다.
     - bash 모듈: `skip_done "<메시지>"` (`devices/*/scripts/lib.sh`의 `SKIP_EXIT=3` → **종료 코드 3**)
     - PowerShell 모듈: `$global:SetupStepSkipped = $true` 후 `return` ([silent-log.ps1](../../tools/silent-log/silent-log.ps1)의 `Invoke-Step`이 `SKIP`으로 기록)
   - 일부만 되어 있으면 빠진 부분만 설치·복구하고 정상 종료(0)한다.
   - 실패하면 3이 아닌 종료 코드(1 등)로 끝난다. 진입점은 실패한 모듈 뒤에도 다음 모듈을 계속 실행하고 끝에 `OK`/`SKIP`/`FAIL` 요약을 낸다([run_modules.sh](../../devices/_shared/run_modules.sh), `Invoke-Step`).
2. **N번 재실행해도 안전**: 재실행으로 cron·systemd·PATH·설정 항목이 중복되거나 사용자가 손으로 바꾼 값이 덮이지 않는다. 재실행 경로에서는 다운로드·설치·파일 쓰기를 하지 않는다.
3. **`--dry-run`은 아무것도 바꾸지 않는다**:
   - bash 모듈: `--dry-run` 인자를 받는다. PowerShell 모듈은 저장소 관례대로 `[switch]$CheckOnly`를 쓴다.
   - 상태를 **실제 실행과 똑같은 판정 함수**로 검사하고, 바꿀 항목만 `[<모듈>] would <작업>` 형식으로 출력한 뒤 종료한다.
   - 금지: 설치·다운로드·설정 파일 쓰기·폴더/로그 디렉터리 생성·서비스 재시작·cron 등록·임시 파일 생성.
   - 바꿀 것이 없으면 `SKIP`과 같이 종료한다(bash는 3, PowerShell은 `SetupStepSkipped`와 `return`). 바꿀 것이 있으면 계획만 출력하고 0으로 끝낸다.
   - `--dry-run`에서 3이 나오면 진입점 요약에서는 `SKIP`으로 보일 뿐, 실제 변경이 없다는 뜻이다.
4. **출력·종료 코드는 기존 규약을 그대로 쓴다**: 성공 0 / SKIP 3 / 실패 1(기타). 로그는 공용 `log_console` / `Write-LogConsole`을 쓴다.

### bash 모듈 최소 골격

```bash
#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/lib.sh"

DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

mytool_installed() { command -v mytool >/dev/null 2>&1; }
mytool_configured() { grep -qx 'key=value' "$HOME/.config/mytool.conf" 2>/dev/null; }

if mytool_installed && mytool_configured; then
  skip_done 'mytool is already configured, skipped'
fi

if [[ $DRY_RUN -eq 1 ]]; then
  mytool_installed || log_console 'setup_mytool' 'would install mytool'
  mytool_configured || log_console 'setup_mytool' 'would write ~/.config/mytool.conf: key=value'
  exit 0
fi

mytool_installed || { log_console 'setup_mytool' 'Installing mytool'; install_mytool; }
mytool_configured || write_mytool_config
log_console 'setup_mytool' 'mytool setup done'
```

### PowerShell 모듈 최소 골격

```powershell
param([switch]$CheckOnly)
$ErrorActionPreference = 'Stop'

if ((Test-MytoolInstalled) -and (Test-MytoolConfigured)) {
    Write-LogConsole 'setup-mytool' 'mytool is already configured, skipped'
    $global:SetupStepSkipped = $true
    return
}

if ($CheckOnly) {
    if (-not (Test-MytoolInstalled)) { Write-LogConsole 'setup-mytool' 'would install mytool' }
    if (-not (Test-MytoolConfigured)) { Write-LogConsole 'setup-mytool' 'would write settings' }
    return
}

if (-not (Test-MytoolInstalled)) { Install-Mytool }
if (-not (Test-MytoolConfigured)) { Set-MytoolConfig }
Write-LogConsole 'setup-mytool' 'mytool setup done'
```

### 검증 체크리스트

- [ ] 두 번 연속 실행: 1회차 `OK`, 2회차 `SKIP`(bash 종료 코드 3 / PowerShell `SetupStepSkipped`)
- [ ] 설정을 하나 일부러 지운 뒤 재실행: 그 부분만 복구되고 설치는 다시 돌지 않음
- [ ] `--dry-run`(또는 `-CheckOnly`)을 미설정 상태와 설정 상태 양쪽에서 실행: 파일·폴더·서비스·cron 변경 0건, 미설정이면 `would ...` 출력 후 0, 설정 상태면 3(또는 `SetupStepSkipped`)
- [ ] `--dry-run` 실행 뒤 `git status`와 로그·임시 폴더에 변화 없음
- [ ] 문법 검사 통과: `bash -n`·ShellCheck 또는 PowerShell 파서·PSScriptAnalyzer

## 2. 기존 `devices/*/setup*` 현황 (읽기 전용 점검)

`main` @ `7a968c6f` 기준 파일 내용으로 확인했다(실기 실행 없음 — `silent-oracle-1`·`imac-27-2019` bash 8개는 로컬 목으로 `SKIP`과 부분 복구 경로를 확인). 판정 기준: bash 모듈은 `skip_done`·`SKIP_EXIT`·`exit 3` 호출, PowerShell 모듈은 `$global:SetupStepSkipped`, dry-run은 `--dry-run`·`-CheckOnly`·`-DryRun`·`/dryrun` 인자 처리.

| 장비 | 진입점 | 설치 모듈 | SKIP 지원 | dry-run / 상태 확인 | 미지원·비고 |
| --- | --- | --- | --- | --- | --- |
| `generic-ubuntu` | `setup.sh` | 5 (bash) | 5/5 (`exit 3`) | 없음 (`setup.sh --dry-run`은 `--cleanup` 전용) | — |
| `imac-27-2019` | `setup.sh` | 44 (bash) | 44/44 | 없음 | `setup_rea.sh`·`setup_graphify.sh`는 설치·등록 상태를 확인해 이미 되어 있으면 `SKIP`(3), 빠진 에이전트만 등록 |
| `jetson-nano-b01` | `setup.sh` | 4 (bash) | 4/4 | 없음 | — |
| `pi4-2gb` | `setup.sh` | 4 (bash) | 4/4 | 없음 | — |
| `pi4-display` | `setup.sh` | 18 (bash) | 18/18 | 없음 | — |
| `pi5` | `setup.sh` | 6 (bash) | 6/6 | 없음 | — |
| `b150m-am2` | `setup_host.sh`, `vm/*/setup_vm.sh` | 13 (bash) | 13/13 | 없음 | — |
| `silent-oracle-1` | `setup.sh` | 7 (bash) | 7/7 (`exit 3`) | 없음 | 진입점 `setup.sh`는 `setup-tailscale.sh`·`setup-a1-retry.sh` 2개만 실행하고 나머지는 ssh에서 개별 실행. `setup-exit-node.sh`는 sysctl 값·`tailscale debug prefs`로 상태 확인 |
| `byt-t1` | 없음 | 1 (bash) | 1/1 (`exit 3`) | 없음 | `setup.sh` 없이 `scripts/setup_tailscale.sh` 직접 실행 |
| `silent-gcp-1` | 없음 | 1 (bash) | 1/1 (`exit 3`) | 없음 | `setup.sh` 없이 `scripts/setup_tailscale.sh` 직접 실행 |
| `desktop` | `setup.ps1` | 92 (PowerShell) | 92/92 (`SetupStepSkipped`) | `-CheckOnly` 5개 (`aside`·`discord`·`glassist`·`hermes-agent-bridge`·`hermes-desktop`) | — |
| `generic-windows` | `setup.ps1`, `setup.cmd` | 35 (PowerShell) | 34/35 (`SetupStepSkipped`) | `setup.cmd /dryrun` 전체 실행 · `-CheckOnly` 1개 (`setup-hermes-agent.ps1`) · `setup.ps1 -DryRun`은 `-Cleanup` 전용 | `setup-log-shipper.ps1`은 설치 단계가 아닌 로그 전송 헬퍼 |
| `thinkpad-s2-2g` | `setup.ps1` | 1 (PowerShell) | 1/1 | 없음 | — |
| `titan-s260` | `setup.ps1` | 2 (PowerShell) | 2/2 | 없음 | — |
| `asus-b85m-g` | `setup.ps1` | 0 | 공용 모듈 따름 | 공용 모듈 따름 | `generic-windows` standard와 공용 `setup-tailremote.ps1` 호출만 함 |
| `samsung-550xda` | `setup.ps1` | 0 | 공용 모듈 따름 | 공용 모듈 따름 | `generic-windows` lite와 공용 모듈 호출만 함 |
| `sm-t330` | 없음 | 1 (PowerShell) | 0/1 | 없음 | `scripts/setup-phonebox-pairing.ps1`은 `-Serial` 필수인 페어링 보조 스크립트로 설치 모듈이 아님 |

요약:

- **`SKIP_EXIT=3`을 쓰는 bash 모듈**: 103/103.
- **`SetupStepSkipped`를 쓰는 PowerShell 설치 모듈**: 129/129 (설치 단계가 아닌 로그 전송 헬퍼 1개와 `sm-t330` 페어링 보조 1개는 제외).
- **`--dry-run`/`/dryrun`을 지원하는 셋업 진입점**: `generic-windows/setup.cmd`의 `/dryrun` 1개. `generic-ubuntu/setup.sh --dry-run`과 `generic-windows/setup.ps1 -DryRun`은 `--cleanup`/`-Cleanup` 전용이라 설치 단계는 확인하지 않는다.
- **모듈 단위 상태 확인 스위치**: bash 모듈 0개, PowerShell 모듈 6개(`-CheckOnly`, `desktop` 5 + `generic-windows` 1). 모듈 단위 `--dry-run` 계약을 갖춘 셋업 모듈은 아직 없다.
