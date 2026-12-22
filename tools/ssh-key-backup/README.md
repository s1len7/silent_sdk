# ssh-key-backup

`~/.ssh`의 SSH 개인키를 Bitwarden/Vaultwarden 볼트에 SSH key 항목으로 백업하는 PowerShell 스크립트입니다. `bw` CLI를 사용합니다.

## 준비

1. [Bitwarden CLI](https://bitwarden.com/help/cli/)를 설치합니다.
2. 자체 호스팅 Vaultwarden이면 서버를 먼저 지정합니다. 주소는 저장소에 적지 않습니다.

```powershell
bw config server <서버 주소>
bw login
```

## 사용

```powershell
# 볼트에 닿지 않고 키 목록과 지문만 확인
.\backup-ssh-keys-to-vaultwarden.ps1 -CheckOnly

# 실제 백업 (마스터 비밀번호 입력)
.\backup-ssh-keys-to-vaultwarden.ps1

# 다른 폴더, 제외 패턴 지정
.\backup-ssh-keys-to-vaultwarden.ps1 -SshDir D:\keys -Exclude 'old_*'
```

## 동작

- `.ssh` 폴더에서 개인키(`id_*`, `*.key`, `*.pem`, 공개키 짝이 있는 파일)를 자동으로 찾습니다. `.pub`와 PuTTY 형식(`.ppk`)은 제외합니다.
- 개인키에서 공개키와 지문(SHA256)을 구하고, `~/.ssh/config`의 `IdentityFile` 연결로 어느 호스트에 쓰는 키인지 항목 이름과 메모에 붙입니다.
- 볼트에 같은 지문의 SSH key 항목이 이미 있으면 건너뜁니다.
- 키 값은 화면에 표시하지 않습니다. 끝나면 볼트를 다시 잠급니다.
- 암호(passphrase)가 걸린 개인키는 읽지 못하고 실패로 표시합니다. 볼트 항목에는 암호를 넣을 칸이 없어, 풀린 상태의 키만 백업할 수 있습니다.
