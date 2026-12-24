# 수도코드

## 현재 구조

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

## 워커 분리안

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

## 관련 문서

- [agent-scheduler.md](agent-scheduler.md)
- [muse-current-scheduler.md](muse-current-scheduler.md)
