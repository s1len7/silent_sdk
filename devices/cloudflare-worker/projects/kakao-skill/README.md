# kakao-skill

카카오톡 채널 챗봇 스킬 서버 시험용 Worker. 받은 발화를 그대로 되돌려준다.

- 주소: https://kakao-skill.s1lentium.workers.dev
- 배포: desktop 클론에서 `wrangler deploy` (토큰은 Vaultwarden `CLOUDFLARE_API_TOKEN`)
- 챗봇 관리자센터 스킬 URL에 위 주소를 등록하고 폴백 블록에 연결한다.

## 데이터 구조 (ER 다이어그램)

메시지는 Supabase `silent-supabase` 프로젝트의 `kakao_messages` 표에 저장한다.
`health` 표는 정지 방지 조회용이다. 본인 등록 ID는 Cloudflare D1
`kakao_owner` 표에 따로 둔다. 30일 지난 메시지는 매일 자동 삭제한다.

```mermaid
erDiagram
    kakao_messages {
        bigint id PK "자동 증가"
        timestamptz created_at "수신 시각"
        text utterance "받은 메시지"
        text reply "보낸 답장"
        text sender_id "발신자 식별자"
    }
    health {
        int id PK "1 고정"
        timestamptz checked_at "확인 시각"
        text note "ok"
    }
    kakao_owner {
        text id PK "본인 sender_id (D1)"
    }
    kakao_owner ||--o{ kakao_messages : "sender_id 일치 시 번역"
```

## 단체방 봇 웹훅 (2026-12-31 추가)

채널봇 스킬 서버와 같은 Worker에 단체방 봇 웹훅 경로를 얹었다. Supabase
secret과 정지 방지 cron을 공유하고, 채널봇과 단톡봇의 신원 연결도 같은
서버에서 처리하기 위해서다.

- 웹훅 URL: `https://kakao-skill.s1lentium.workers.dev/bot/webhook`
- 수신: `POST`만 허용. 카카오 콘솔 웹훅 커스텀 헤더 `x-bot-secret` 값이
  Worker secret `BOT_WEBHOOK_SECRET`과 같아야 한다. 다르면 401, secret이
  없으면 503으로 닫는다.
- 응답: DISPATCH 이벤트(`{ op, t, d }`)를 받으면 본문 없는 204를 바로
  돌려주고(카카오 제한 1초), 큐 적재는 `ctx.waitUntil`로 뒤에서 한다.
- 큐: Supabase `bot_events` 표에 `event_id`(기본키), `event_type`,
  `payload`(이벤트 `d` 전체), `status`(기본 `pending`)로 넣는다.
  `resolution=ignore-duplicates`라 같은 이벤트가 다시 와도 한 번만 쌓인다.
  이벤트에 ID가 없으면 페이로드 SHA-256을 ID로 쓴다.
- `payload`에는 콜백 토큰이 들어 있어 비밀값이다. 로그에 남기지 않고,
  RLS는 anon insert만 허용한다(select·update·delete 정책 없음).
- Oracle 워커가 `bot_events`를 폴링해 처리하고 콜백 답장을 보내는 부분은
  다음 단계다. 폴링 쪽 읽기 권한 방식은 그때 정한다.
- 로컬 시험: `node test-bot-webhook.mjs` (Supabase는 mock으로 대체).

`bot_events` 표 생성 SQL (Supabase 대시보드 SQL Editor에서 1회 실행):

```sql
create table public.bot_events (
  event_id text primary key,
  event_type text not null,
  payload jsonb not null,
  status text not null default 'pending',
  attempts int not null default 0,
  last_error text,
  received_at timestamptz not null default now(),
  processed_at timestamptz
);
create index bot_events_pending_idx
  on public.bot_events (status, received_at);
alter table public.bot_events enable row level security;
create policy "anon insert only"
  on public.bot_events for insert to anon with check (true);
```
