# SSH 경로 구조와 진단

> 판단 기준은 [SKILL.md](../SKILL.md)의 지침 절을 따른다.

## 경로 구조 (왜 끊긴 것처럼 보이는가)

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

## 진단 순서 (증상 → 원인)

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
   이름 변경·신규 장비면 [config-and-registration.md](config-and-registration.md)의
   "장비 이름 변경·신규 등록" 절로 별칭을 등록한다.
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

## config 규칙

- 위치는 `~/.ssh/config`(권한 600), 장비마다 `Host` 별칭에 `HostName`, `User`,
  `IdentityFile`(절대 경로 — `~`는 root 홈으로 풀린다), `ProxyCommand`,
  `UserKnownHostsFile /home/hatch/.ssh/known_hosts`,
  `StrictHostKeyChecking accept-new`를 등록한다.
- tailnet 접미사 패턴은 자기 tailnet으로 좁힌다. 넓은 `*.ts.net` 패턴을 쓰지
  않는다.
- 계정을 모르는 장비는 추측해 넣지 말고 주석으로 남기고 미확정으로 보고한다.
  계정 없이 접속하면 root로 잡혀 인증이 실패한다.
- config를 고치면 plain ssh 실접속으로 검증한 뒤 보고한다.
