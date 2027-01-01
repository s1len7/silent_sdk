---
name: ssh-ops
description: 장비 SSH 접속이 끊겼거나 안 될 때, SSH 경로·설정(~/.ssh/config, ProxyCommand, 심볼릭 링크)을 만들거나 고칠 때, 장비 이름이 바뀌어 접속 별칭을 등록할 때 사용. "SSH 끊겼다", "SSH 접속이 안 돼", "또 끊겼다", scp 실패 같은 보고를 받으면 장비·네트워크·권한 설정을 탓하기 전에 이 절차로 진단한다. 일반 SSH 개념 질문에는 쓰지 않는다.
metadata:
  author: silent
  origin: custom
---

# SSH 운영·진단

이 문서는 SSH 진단·복구 절차의 정본이며, 판단 기준은 저장소 `AGENTS.md`를
따른다. 아래 §1은 절차 수행에 필요한 최소 기준만 옮긴 것이다. 충돌하면
`AGENTS.md`를 우선하고 충돌을 보고한다.

## 1. 지침 (판단 기준·금지)

- **장비를 먼저 탓하지 않는다.** "SSH 끊겼다" 보고의 실제 원인은 대부분 접속하는
  쪽(에이전트 환경)의 경로·설정 문제였다. 장비·네트워크·권한 설정을 원인으로
  말하기 전에 §3 진단 순서를 끝까지 밟는다.
- **권한 설정 변경을 요구하지 않는다.** 배너에 "Outbound SSH is turned off …
  switch ssh from Deny to Ask" 같은 문구가 떠도 그것은 잘못된 경로로 나갔다는
  증거일 뿐, 권한 설정을 바꾸라는 뜻이 아니다. 지시자에게 설정 변경을 요청하기
  전에 정식 경로로 실접속해 본다.
- **원인은 실측으로 확정한다.** 현재 시각의 측정값만 근거로 쓰고, 예전 측정
  결과는 날짜를 붙여 구분한다. 확인한 것과 미확인을 나눠 보고한다.
- **복구는 조용히, 보고는 분명히.** 링크 재생성처럼 되돌릴 수 있고 사전 승인된
  복구는 바로 하고 보고에 적는다. 그 밖의 설정 파일 내용 변경·장비 쪽 변경은
  계획 제시 후 승인받아 한다.
- **비밀값·개인정보를 넣지 않는다.** 키 파일 경로만 적고 키 내용, 실제 내부
  주소, 이메일은 스킬·설정 예시에 적지 않는다. 예시는 `<placeholder>`로 쓴다.

## 2. 경로 구조 (왜 끊긴 것처럼 보이는가)

이 스킬은 Muse VM에서 접속할 때만 적용한다. desktop 등 다른 장비에서 실행 중인
에이전트는 프록시·링크 절차를 적용하지 않는다.

- Muse VM에서 tailnet 장비 SSH는 직접 연결이 아니라 Tailscale 프록시
  (3130 포트 CONNECT)를 거쳐야 한다. 정해진 경로는 헬퍼
  `~/workspace/pc-agents/proxy_connect.py`를 `ProxyCommand`로 지정하는 것이다.
  헬퍼는 터널 연결 단계만 최대 3회 재시도하고, 명령 실행 뒤 끊김은 중복 실행
  위험 때문에 재시도하지 않는다.
- `ProxyCommand` 없이 직접 `ssh`를 실행하면 일반 출구(egress) 프록시에 닿아
  배너 단계에서 끊긴다. 장비가 멀쩡해도 "끊겼다"로 보인다.
- 실행 환경이 root로 도는 경우 ssh는 `~/.ssh/config`가 아니라
  `/root/.ssh/config`를 읽는다. 그래서 `/root/.ssh/config` →
  `/home/hatch/.ssh/config` 심볼릭 링크를 유지한다. `/root`는 VM 교체·서비스
  재시작 때 사라지므로 링크도 함께 휘발된다(2026-12-27, 12-28, 12-29,
  2027-01-01 재발 실측).
- 자동 복구 hook `ssh-config-link-watch`가 60초 간격으로 링크를 확인하고 없으면
  조용히 재생성한다(에이전트를 깨우지 않음). `~/.ssh/config` 파일 자체가 없으면
  깨운다. VM 교체 직후 최대 60초는 링크가 없을 수 있다.
- 장비 이름이 바뀌면 config 별칭도 함께 등록해야 한다. 새 이름이 config에 없으면
  프록시 경로를 못 타고 직접 연결로 나가 배너 단계에서 reset된다
  (2026-12-29 장비 이름 변경 때 실측).

## 3. 진단 순서 (증상 → 원인)

순서대로 확인하고, 해당 단계에서 원인이 확정되면 거기서 멈춘다.

1. **대상·링크 확인**: `ls -la ~/.ssh/config /root/.ssh/config` — 대상 파일이
   없으면 링크를 만들지 말고 보고한다. 링크가 없으면 재생성하고, 실파일이
   있으면 덮어쓰지 말고 내용 확인 후 보고한다.
   ```bash
   mkdir -p /root/.ssh && ln -s /home/hatch/.ssh/config /root/.ssh/config
   ```
   재발 보고면 VM 부팅 시각(`uptime -s`)과 hook 로그의 repaired 시각을 대조해
   교체 직후 구간인지 확인한다.
2. **config 적용 확인**: `ssh -G <호스트> | grep -iE '^(user|hostname|proxycommand) '`
   — `proxycommand` 줄이 없으면 그 이름이 config에 등록되지 않은 것이다.
   이름 변경·신규 장비면 §5로 별칭을 등록한다.
3. **실접속**: config 외 경로는 지정하지 않고 확인한다.
   ```bash
   ssh -o BatchMode=yes -o ConnectTimeout=15 <호스트> hostname < /dev/null
   ```
4. **증상별 해석**:
   - 배너에 "Outbound SSH is turned off" → 잘못된 경로(1·2단계 문제). 권한 설정
     문제가 아니다.
   - 배너 단계 `Connection reset by peer` → config에 없는 이름이거나 프록시 경로
     미적용. 2단계로 돌아간다.
   - `Connection closed by UNKNOWN port 65535` → 인증 전에 터널 구간에서 닫힌
     것. 장비 sshd 문제가 아니다. `hostname` 같은 읽기 전용 시험만 재시도하고,
     상태 변경 명령은 실행 여부 확인 전에는 재실행하지 않는다.
   - 프록시 경유 배너 시간 초과 → 장비 쪽 문제일 수 있다(절전, 재부팅 직후,
     sshd 미기동). 다른 장비가 되는지 대조해 구간을 좁힌다. 재부팅 직후면
     로그인·sshd 기동을 기다렸다가 다시 시험한다.
   - 호스트 키 변경 경고(`REMOTE HOST IDENTIFICATION HAS CHANGED`) →
     known_hosts를 바로 지우지 않는다. 장비 재설치·교체 사실이 확인될 때만
     해당 항목을 지우고 재등록한다.
   - 인증 거부(`Permission denied`) → 계정·키 조합 문제. Windows 관리자 계정은
     `C:\ProgramData\ssh\administrators_authorized_keys`에서 키를 확인하므로,
     OS 재설치 후 이 파일 복원 여부를 확인한다.
5. **대조**: desktop·NAS·클라우드 장비 중 최소 2곳을 같은 방식으로 시험해
   "한 장비만"인지 "전부"인지 가른다. 전부 안 되면 접속하는 쪽, 한 곳만 안 되면
   그 장비 쪽이다.

## 4. config 규칙

- 위치는 `~/.ssh/config`(권한 600), 장비마다 `Host` 별칭에 `HostName`, `User`,
  `IdentityFile`(절대 경로 — `~`는 root 홈으로 풀린다), `ProxyCommand`,
  `UserKnownHostsFile /home/hatch/.ssh/known_hosts`,
  `StrictHostKeyChecking accept-new`를 등록한다.
- tailnet 접미사 패턴은 자기 tailnet으로 좁힌다. 넓은 `*.ts.net` 패턴을 쓰지
  않는다.
- 계정을 모르는 장비는 추측해 넣지 말고 주석으로 남기고 미확정으로 보고한다.
  계정 없이 접속하면 root로 잡혀 인증이 실패한다.
- config를 고치면 plain ssh 실접속으로 검증한 뒤 보고한다.

## 5. 장비 이름 변경·신규 등록

1. 새 이름을 기존 `Host` 줄에 별칭으로 추가하거나 새 블록을 만든다.
   tailnet 이름이 실제로 바뀌었으면 `HostName`도 새 이름으로 갱신한다.
   tailnet 이름이 아직 정해지지 않았으면 그 사실을 주석으로 남기고 접속 검증
   전임을 보고한다.
2. `ssh <새 이름> hostname` 응답이 새 이름인지 확인한다.
3. 옛 이름은 지시자가 지우라고 할 때까지 남겨 둔다.

## 6. 자동 복구 hook 규칙

- hook `ssh-config-link-watch`: 60초 간격, 링크가 없으면 조용히 재생성,
  `~/.ssh/config` 자체가 없으면 wake. 스크립트
  `~/hooks/scripts/ssh-config-link-watch.sh`, 로그
  `~/hooks/logs/ssh-config-link-watch.jsonl`.
- hook을 만들거나 고치면 조건을 깨서 검증한다: 링크를 일부러 지우고 dry-run
  실행 → "ssh config link repaired" 확인 → plain ssh 실접속 성공 확인.
- 점검 간격을 바꿀 때는 끊긴 것처럼 보이는 구간(간격만큼)과 부담을 함께 보고한다.

## 7. 키 등록 요청 절차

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

## 8. 보고 규칙

- 결론부터, 확인한 것과 미확인을 구분해 개조식으로 보고한다.
- 원인 보고에는 현재 실측값(시각, 명령, 결과)을 넣는다. 실측 없는 원인 보고는
  보내지 않는다.
- 재발이면 지난 재발 날짜와 이번이 같은 원인인지 다른 원인인지 밝힌다.
- 방지책을 적용했으면 깨뜨려 검증한 결과까지 보고한다.
