# SSH 별칭·hook·키 등록

> 판단 기준은 [SKILL.md](../SKILL.md)의 지침 절을 따른다.

## 장비 이름 변경·신규 등록

1. 새 이름을 기존 `Host` 줄에 별칭으로 추가하거나 새 블록을 만든다. 새 블록의 `ProxyCommand`·`IdentityFile`·호스트 키 설정은 [diagnosis.md](diagnosis.md)의 config 규칙을 따른다.
   tailnet 이름이 실제로 바뀌었으면 `HostName`도 새 이름으로 갱신한다.
   tailnet 이름이 아직 정해지지 않았으면 그 사실을 주석으로 남기고 접속 검증
   전임을 보고한다.
2. `ssh <새 이름> hostname` 응답이 새 이름인지 확인한다.
3. 옛 이름은 지시자가 지우라고 할 때까지 남겨 둔다.

## 자동 복구 hook 규칙

- hook `ssh-config-link-watch`: 60초 간격, 링크가 없으면 조용히 재생성,
  `~/.ssh/config` 자체가 없으면 wake. 스크립트
  `~/hooks/scripts/ssh-config-link-watch.sh`, 로그
  `~/hooks/logs/ssh-config-link-watch.jsonl`.
- hook을 만들거나 고치면 조건을 깨서 검증한다: 링크를 일부러 지우고 dry-run
  실행 → "ssh config link repaired" 확인 → plain ssh 실접속 성공 확인.
- 점검 간격을 바꿀 때는 끊긴 것처럼 보이는 구간(간격만큼)과 부담을 함께 보고한다.

## 키 등록 요청 절차

- 장비에 에이전트 공개키가 없어 접속이 거부되면, 명령만 던지지 말고 접속 창을
  띄워 드릴지 먼저 물어본다. 승인하면 desktop에 SSH 창을 띄운다
  (예약 작업 `/it` + `conhost.exe powershell -NoExit -Command ssh <계정>@<주소>`).
- 등록 명령은 권한 설정까지 한 줄로 준다. 권한이 빠지면 키가 무시된다
  (2027-01-01 pi4 실측).
  ```bash
  mkdir -p ~/.ssh && echo '<공개키>' >> ~/.ssh/authorized_keys && chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys
  ```
- 계정은 추측하지 않는다. 접속 창 프롬프트나 `whoami`로 확인한 계정으로
  재접속 시험한다. 등록했다고 하면 바로 실접속해 검증하고 결과를 보고한다.
