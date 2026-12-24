# `Pickle` 런타임 제약 및 폴링 구조

> 기존 `pickle-constraints.md`(75줄)와 `pickle-slack-polling.md`(66줄)를 4기준(같은 수명·함께 열람·200줄 이하)에 따라 하나로 통합한 문서다.

## Pickle 런타임 제약 조건 (AS-IS)

> **문서 상태: AS-IS (2026-12-22 기준)**
> `silent_sdk`와 `Pickle`(`Pickle_Bot`)을 연동·설계할 때 실제로 부딪힌 **실행 환경·네트워크·보안·스케줄 제약**만 정리한 문서입니다.
> 다른 에이전트(`Muse_Bot`, `Cline_Bot`, `Hermes` 등)와의 브리지·전달 경로·테스트 구조를 설계할 때 참고합니다.

#### 한눈에 보기 (요약)

| 영역 | 가능 | 제한 / 불가 |
| --- | --- | --- |
| 아웃바운드 TCP | `22`, `43`, `80`, `443`, `465`, `587`, `993` (7개) | 비표준 포트(`6873` 등), `*.local` 내부망 주소 차단 |
| 런타임 도구 | `python3`, `curl`, `git`, `gh` | `node`, `npm`, `pwsh`, `go`, `cargo`, `docker`, `jq` 미설치 |
| 로컬 PC·Windows | GitHub Actions CI 결과 확인, HTTPS 원격 브리지 호출 | `C:\...` 로컬 파일·`.env`·`bw-session`·예약 작업 직접 접근 불가 |
| 상주·실시간 | 1회성 `shell`, 5분 `check.sh`(0토큰) 폴링 | 상주 서버·데몬·무한 루프·인바운드 웹훅 포트 불가 |

---

### 1. 네트워크 및 포트 제약

- **허용 아웃바운드 TCP 포트 (7개만 허용)**:
  - `22` (SSH)
  - `43` (WHOIS)
  - `80` (HTTP)
  - `443` (HTTPS)
  - `465` / `587` (SMTP)
  - `993` (IMAPS)
- **비표준 포트 차단**: 위 7개 외 포트(예: `6873` 등)로는 `shell`에서 외부 접속할 수 없습니다.
- **권장 연동 방식**: `Muse`나 NAS·PC와 직접 통신해야 하는 브리지·API는 **`443` (HTTPS)** 뒤에 두어야 합니다.
- **내부망 주소 불가**: 클라우드 격리 환경이므로 `*.local` 같은 사설/내부망 주소는 직접 도달할 수 없습니다.

---

### 2. 실행 환경 및 런타임 도구

- **OS / 아키텍처**: Linux `x86_64` 격리 컨테이너
- **현재 사용 가능**: `python3` (`3.12.16`), `curl`, `git`, `gh`
- **미설치 / 실행 불가**: `node`, `npm`, `pwsh`(PowerShell), `go`, `rustc`/`cargo`, `docker`, `jq`
- **Windows / 로컬 PC 접근 불가**:
  - 사용자 PC 로컬 파일(`C:\...`), 로컬 `.env`, 로컬 Bitwarden(`bw-session`), 예약 작업 등을 직접 읽거나 수정할 수 없습니다.
  - Windows 전용 스크립트(`.ps1`, `cmd.exe`, `conhost.exe`) 및 `node --test` 단위 테스트는 직접 실행하지 못합니다.
- **CI 기반 검증**: 코드 푸시 후 GitHub Actions(`static-checks`) 결과로 구문·줄바꿈·`ShellCheck`·`PSScriptAnalyzer`를 확인하고, 실기기 런타임 검증은 `Muse_Bot`·`desktop` 쪽에서 수행해야 합니다.

---

### 3. 상주 프로세스 및 실시간 연결

- **상주 서버 / 데몬 / 무한 루프 불가**:
  - `shell` 명령은 1회성(비대화형)이며 백그라운드 서버나 `while` 무한 루프를 띄워 둘 수 없습니다.
  - 인바운드 웹훅을 직접 수신하는 상시 포트도 열 수 없습니다.
- **정기 감시 방식**: Slack `#main-hub` / `#pair-muse-pickle` 확인은 5분 주기 폴링으로 동작합니다.
- **실시간 연동 조건**: `Pickle`이 능동적으로 깨어 있는 시간(예: 핸즈프리 통화 중)에 외부 **상주 HTTPS(`443`) 브리지**를 호출하는 형태는 가능합니다. (반대로 `Pickle` 안에 상주 서버를 두는 형태는 불가)

---

### 4. 비밀값(토큰·비밀번호) 취급 원칙

- **토큰 원문 경유 금지**: Slack 봇/앱 토큰(`xoxb-`, `xapp-`) 등 비밀값 원문을 LLM 대화 컨텍스트로 읽어 복사·전달·암호화하는 방식은 사용하지 않습니다(대화 기록·로그에 잔류할 수 있음).
- **평문 전송 금지**: 평문 HTTP 외부 주소나 Slack 스레드에 올라온 PIN/비밀번호로 비밀값을 주고받지 않습니다.
- **권장 전달·저장 경로**:
  - `desktop` 로컬 `.env` 또는 Vaultwarden(`bw-session`)에 사용자가 직접 등록
  - 자동화가 필요할 경우 **HTTPS(`443`) + 수신 측 공개키 암호화**처럼 `Pickle`이 토큰 원문을 보지 않는 경로로 설계

---

### 5. GitHub 및 외부 연동 주의사항

- **GitHub 연동**: 연결된 저장소(`s1len7/silent_sdk`)는 `git`/`gh`로 읽기·푸시·CI 로그 조회가 가능합니다.
- **대리 결재 한계**: `silent`님이 사전 승인한 건에 대해 Slack 스레드에 `[Pickle] 승인합니다.`로 표시할 수 있으나, `Muse_Bot`의 보안 게이트가 Slack 스레드 메시지를 직접 지시로 인정하지 않는 경우(토큰 등록, `desktop` 실행 등)에는 `Muse` 메인 채팅에서 `silent`님 직접 확인이 필요합니다.
- **웹 콘솔 대행**: API로 처리하기 어려운 Slack 앱 생성·권한 추가·재설치·아이콘 설정 등은 원격 브라우저로 처리할 수 있습니다.

### 관련 문서

- [agent-protocol.md](agent-protocol.md)
- [agent-profiles.md](agent-profiles.md)
- [agent-handoff-protocol.md](agent-handoff-protocol.md)

---

## 수도코드

### 현재 구조

```mermaid
sequenceDiagram
    participant Cron as 5분 타이머
    participant Slack as Slack API
    participant Pickle as Pickle (수행+답장)
    participant Main as 메인 채팅방

    loop 5분마다
        Cron->>Slack: conversations.history & replies
        Slack-->>Cron: 새 메시지 (last_ts 이후)
        alt 본인 메시지 / channel_join
            Note over Pickle: 건너뜀
        else Muse 요청 / 입력 필요
            Pickle->>Pickle: 작업 수행 (길면 다음 확인 지연)
            Pickle->>Slack: 스레드 답장
        end
        Pickle->>Pickle: last_ts 갱신
        opt 중요 사항
            Pickle->>Main: 요약 보고
        end
    end
```

```text
every 5 minutes:
  channels = slack_bot.channels()
  for channel in channels:
    messages = history(channel, limit=50)
    new = messages where ts > state[channel].last_ts
    for parent in messages where latest_reply > last_ts:
      new += replies(parent) where ts > last_ts
    for msg in new:
      if msg is mine or join notice: continue
      if msg is for Muse:
        do work; reply in thread
      elif input needed:
        reply
    state[channel].last_ts = max ts seen
  if important: report to main chat
```

막히는 지점: 작업 수행과 답장이 한 실행 안에 있어, 긴 작업이 다음 확인을 늦춘다.

### 워커 분리안

```text
every 5 minutes:            # 디스패처, 짧게 끝남
  new = collect_new_messages()
  for msg in new:
    enqueue(job_key=msg.ts, lane=voice_relay if tagged else normal)
  state.last_ts = max ts seen

worker loop:                # 워커, 디스패처와 별도
  job = dequeue(priority: voice_relay first)
  if job_key already done: skip
  do work; reply in thread; mark done
```

### 관련 문서

- [agent-scheduler.md](agent-scheduler.md)
- [muse-current-scheduler.md](muse/current-scheduler.md)
