# bw-session

Bitwarden CLI 볼트를 터미널과 재부팅을 넘어 풀린 상태로 유지하는 도구입니다.
마스터 비밀번호와 평문 세션 키는 저장하지 않습니다.

## 동작

- `Unlock-BwVault`: `bw unlock`으로 마스터 비밀번호를 한 번 입력받아 세션 키를
  Windows DPAPI(현재 Windows 계정에 묶인 암호화)로
  `%LOCALAPPDATA%\silent-sdk\bw-session.dpapi`에 저장합니다.
- `Get-BwSession`: 저장된 세션 키를 복호화해 현재 터미널의 `BW_SESSION`에 넣습니다.
  이후 `bw` 명령은 마스터 비밀번호 없이 동작합니다.
- `Lock-BwVault`: 볼트를 잠그고 저장된 세션 키 파일을 지웁니다.
- 볼트를 잠그거나 로그아웃하면 저장된 세션 키는 무효가 되어 `Unlock-BwVault`를
  다시 실행해야 합니다.

## 사용법

```powershell
. .\bw-session.ps1
Unlock-BwVault
bw list items --search example
```

스크립트를 직접 실행하면 `Unlock-BwVault`가 실행됩니다.

## 주의

- 저장된 세션 키가 있는 동안은 같은 Windows 계정으로 도는 프로그램이 복호화할 수
  있어, 볼트가 사실상 풀려 있는 것과 같습니다. 자리를 비울 때는 Windows를
  잠그십시오(Win+L).
- 세션 키 파일은 다른 PC로 복사해도 복호화되지 않습니다.
- 전제: `bw`가 설치되고 Vaultwarden에 로그인돼 있어야 합니다
  (`devices/desktop/scripts/setup-bitwarden-cli.ps1`).

## 공용 시크릿 로더 (`Get-SilentSecret.ps1`)

PowerShell 스크립트는 `Get-SilentSecret -Name <키>`를 dot-source해 다음 순서로 값을 읽습니다.

1. 프로세스 환경 변수 (`$env:<키>`)
2. 저장된 `bw-session`으로 조회한 Bitwarden CLI 항목 (`bw get password <키> --raw`)
3. 저장소 루트 `.env` fallback

대상 시크릿 항목 이름:
- `RELAY_SLACK_BOT_TOKEN`
- `RELAY_SLACK_APP_TOKEN`
- `CLINE_SLACK_BOT_TOKEN`
- `CLINE_SLACK_APP_TOKEN`
- `HERMES_SLACK_BOT_TOKEN`
- `HERMES_SLACK_APP_TOKEN`
- `DUCKDNS_TOKEN` (Node 스크립트는 `process.env` 우선 → `.env` fallback)
