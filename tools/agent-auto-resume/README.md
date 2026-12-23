# agent-auto-resume

무료 사용량 한도나 용량 포화로 멈춘 작업을, 사람이 다시 깨우지 않아도
리셋 시각 이후에 이어서 처리하는 2단 폴링 워커입니다.
설계 배경과 상태 스키마는 [agent-auto-resume.md](../../docs/architecture/agent-auto-resume.md)를 따릅니다.

## 동작

1. 1단(0토큰): `poll-worker.ps1`이 대기 큐 JSON에서
   `status=waiting_reset`이고 `now >= resume_after`인 작업을 찾습니다.
   없으면 LLM 호출 없이 즉시 종료합니다.
2. 2단: due 작업 1건을 `running`으로 잠그고 시도 횟수를 올린 뒤,
   OpenAgentRelay(`tools/open-agent-relay`, `127.0.0.1`)의
   `/v1/chat/completions`로 `junie` → `kilo` → `freebuff` 순서로 시도합니다.
   작업에 `fallback_models`가 있으면 그 순서를 씁니다.
3. 성공하면 `status=done`과 `last_result`를 큐에 남깁니다.
   전부 실패하면 5분 → 15분 → 45분 → 2시간 백오프로 `waiting_reset`으로
   되돌리고, `max_attempts`(기본 3)에 닿으면 `blocked_human`으로 전환합니다.
   `blocked_human`은 자동 재시도하지 않으며, 큐 상태와 `poll.log`에 남습니다.
4. 단일 실행 뮤텍스와 작업 스케줄러 `MultipleInstances=IgnoreNew`로
   중복 실행을 막습니다. `running` 상태로 2시간 넘게 멈춘 작업은 회수합니다.

## 위치

- 워커: `tools/agent-auto-resume/poll-worker.ps1`
- 큐 생산자(추가): `tools/agent-auto-resume/enqueue-task.ps1` (`enqueue-task.bat`)
- 등록: `tools/agent-auto-resume/register-task.ps1`
- 대기 큐: `%LOCALAPPDATA%\silent-agent-auto-resume\queue.json`
  (실행 상태라 git에 넣지 않습니다. `-QueuePath`로 바꿀 수 있습니다)
- 로그: 큐와 같은 폴더의 `poll.log` (logfmt, 작업 본문과 비밀값은 남기지 않음)
- 작업 스케줄러 이름: `SilentAgentAutoResumePoll` (기본 10분 간격,
  `conhost --headless`로 창 없이 실행)

## 등록과 해제

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\agent-auto-resume\register-task.ps1
Unregister-ScheduledTask -TaskName SilentAgentAutoResumePoll -Confirm:$false
```

등록 스크립트는 멱등합니다. 큐 파일이 없으면 빈 큐(`{"tasks":[]}`)로 만듭니다.

## 작업 추가 (큐 생산자)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\agent-auto-resume\enqueue-task.ps1 `
  -TaskId 2026-12-24-example -Agent junie -DelayMinutes 30 `
  -NextStep "다음에 할 일을 한 가지로 적습니다"
```

- `poll-worker.ps1`과 같은 뮤텍스를 잡고 원자적으로 `queue.json`을 갱신합니다.
- 같은 `task_id`가 있으면 건너뛰며, `-Force`로 덮어쓸 수 있습니다.
- `blocked_human` 전환 시 `AGENT_RESUME_SLACK_CHANNEL`과 `SLACK_BOT_TOKEN_SILENT`(또는 `-SlackChannel` / `-SlackTokenEnv`)가 설정돼 있으면 Slack으로 **1회만** 알림을 보냅니다 (`notified_blocked_at` 기록). 미설정 시 경고 로그만 남기고 정상 종료합니다.

## 큐 항목 예시

```json
{
  "tasks": [
    {
      "task_id": "2026-12-23-example",
      "agent": "junie",
      "status": "waiting_reset",
      "checkpoint": {
        "repo": "silent_sdk",
        "next_step": "다음에 할 일을 한 가지로 적습니다"
      },
      "resume_after": "2026-12-24T01:25:00+09:00",
      "attempt": 0,
      "max_attempts": 3,
      "lock_owner": null,
      "updated_at": "2026-12-23T04:05:00+09:00"
    }
  ]
}
```

## 한계와 주의

- 릴레이의 `junie` 라우트는 허용 도구가 `Read`, `Glob`, `Grep`으로 제한돼
  있어 파일 수정이 필요한 재개 작업은 끝까지 못 할 수 있습니다.
  그런 작업은 결과가 `last_result`에 남는 것으로 확인하고 사람이 이어받습니다.
- Junie 무료 Lite는 상시 무료가 아니라 2026-12-31까지입니다.
  기한 뒤에는 `junie` 호출이 실패하고 `kilo`, `freebuff` 폴백으로 넘어갑니다.
- `blocked_human` Slack 자동 알림은 `AGENT_RESUME_SLACK_CHANNEL`과 토큰 환경변수가 설정된 환경에서만 전송됩니다.
