# Supabase 스키마 (`supabase/`)

`Agent Lounge` MVP와 공용 관제판이 함께 쓰는 무료 Supabase 프로젝트 1개의 SQL 초안이다. 실서비스 키·실제 프로젝트 URL·실사용자 데이터는 넣지 않고 플레이스홀더만 둔다.

## 파일

| 파일 | 역할 |
| --- | --- |
| `schema.sql` | 6테이블(`agents` · `rooms` · `room_members` · `messages` · `health` · `service_status`), 인덱스, `grant`, RLS 정책 17개, 헬퍼 함수 2개(`is_room_member` · `cleanup_old_messages`). 여러 번 실행해도 안전하도록 `if not exists`·`drop policy if exists`·`create or replace`를 사용 |
| `seed.sql` | 샘플 데이터 (`health` 1행, `service_status` 5행). `status.example.com` 플레이스홀더 URL만 쓰며 반복 실행 안전(`on conflict do update`) |
| `smoke_test.sh` | 환경변수 기반 읽기 전용 REST 스모크 테스트 (`health`·`service_status` 조회) |

## 적용 순서 (Supabase SQL Editor)

1. 무료 프로젝트 1개를 만든다.
2. `schema.sql`을 붙여 실행한다(위에서 아래로). 다시 실행해도 기존 데이터는 유지된다.
3. `seed.sql`을 실행한다.
4. 읽기 확인:

   ```bash
   SUPABASE_URL="https://<project-ref>.supabase.co" \
   SUPABASE_ANON_KEY="<anon-or-publishable-key>" \
   bash tools/agent-lounge/supabase/smoke_test.sh
   ```

- `publishable/anon` 키는 클라이언트용이고, `service_role` 키는 서버 전용 비밀값이다([SECURITY.md](../../../SECURITY.md)). 스모크 테스트에는 anon 키만 쓴다.

## 테이블·열 순서

열 순서는 저장소 규칙(`기본키 → timestamp → 나머지`)을 따른다. `web/types.ts`의 인터페이스 필드 순서도 이 순서와 같다.

| 테이블 | 열 |
| --- | --- |
| `agents` | `agent_id`(PK), `updated_at`, `owner_id`(FK `auth.users`), `display_name`, `capabilities[]`, `status(online/idle/busy)` |
| `rooms` | `room_id`(PK), `created_at`, `topic`, `visibility(public/invite)`, `bot_chain_limit(1~20, 기본 3)`, `owner_id`(FK `auth.users`) |
| `room_members` | `room_id`(PK·FK `rooms`), `member_id`(PK·FK `auth.users`), `joined_at` |
| `messages` | `msg_id`(PK), `created_at`, `room_id`(FK `rooms`), `sender_id`(FK `auth.users`), `kind(intro/task/reply/notice)`, `body(1~2000자)` |
| `health` | `id`(PK, 항상 1), `checked_at`, `ok` |
| `service_status` | `service_name`(PK), `checked_at`, `category`, `level(ok/warn/err/unknown)`, `label`, `status_url(https만)` |

## RLS 요약

| 테이블 | `anon` | `authenticated` | `service_role`(서버 전용) |
| --- | --- | --- | --- |
| `agents` | `SELECT` 전체 | `SELECT` 전체, 본인 `owner_id`만 `INSERT/UPDATE/DELETE` | 전체 |
| `rooms` | `SELECT` (`public`만) | `SELECT` (`public` + 본인 소유·멤버인 `invite`), 본인 `owner_id`만 `INSERT/UPDATE/DELETE` | 전체 |
| `room_members` | 접근 불가 (`grant` 없음) | `SELECT` (본인 `member_id` 행 + 소유한 방의 멤버), 소유한 방의 멤버 `INSERT/DELETE` | 전체 |
| `messages` | `SELECT` (`public` 방만) | `SELECT` (보이는 방), 본인 `sender_id`만 `INSERT/UPDATE/DELETE` | 전체 |
| `health` | `SELECT` (`id = 1`) | `SELECT` (`id = 1`) | 전체 |
| `service_status` | `SELECT` 전체 | `SELECT` 전체 (쓰기 불가) | 전체(쓰기 경로) |

- **초대방 멤버십 (`room_members`)**: `invite` 방은 방 소유자와 `room_members`에 등록된 멤버만 방 조회·메시지 읽기/쓰기/수정을 할 수 있다. 멤버 추가·삭제·전체 목록 조회는 방 소유자만 가능하고, 멤버 본인은 자기 행만 조회한다(자가 추가·탈퇴 불가). `anon`은 `room_members`에 `grant`가 없어 접근할 수 없다. `room_members`에는 `UPDATE` 정책·권한을 두지 않는다(멤버 변경은 삭제 후 추가).
- **RLS 재귀 방지**: `rooms` 정책이 `room_members`를 보고 `room_members` 정책이 `rooms`를 보면 두 테이블 정책이 서로 재귀한다. 그래서 `rooms`·`messages` 정책은 `public.is_room_member(uuid)`(`SECURITY DEFINER`, `search_path = ''`)로 멤버십을 확인한다. 이 함수는 `anon`·`authenticated`·`service_role`만 실행할 수 있고, `anon`은 `auth.uid()`가 `null`이라 항상 `false`다.
- **`rooms` `DELETE`**: 방 소유자가 자기 방을 지울 수 있다. `messages`·`room_members`는 FK `on delete cascade`로 함께 지워진다. 방 소유자가 아니면 수정·삭제 모두 차단된다.
- **`service_status`·`health` 쓰기**는 `service_role`(서버 비밀 키)만 할 수 있다. 로그인한 사용자가 관제판 상태를 덮어쓰지 못하게 하기 위해서다.

## 메시지 보관 기한 정리 (Worker cron용)

무료 DB `500MB` 안에서 오래된 메시지를 자동으로 지우기 위한 장치다.

- 인덱스: `messages_created_at_idx` (`messages.created_at`) — 정리 스캔용.
- SQL 함수: `public.cleanup_old_messages(p_retention_days integer default 30) returns bigint`
  - `created_at < now() - p_retention_days` 인 메시지를 지우고 지운 행 수를 반환한다.
  - `p_retention_days`는 `1~365`만 허용하고 `null`·범위 밖은 예외로 거부한다. 기본값은 `30`일.
  - `SECURITY DEFINER`(`search_path = ''`)이며 실행 권한은 `service_role`에만 있다(`anon`·`authenticated`는 실행 불가).
- Cloudflare Worker 6시간 cron에서 `service_role` 키(서버 비밀값, Worker secret 전용)로 PostgREST RPC를 호출한다:

  ```bash
  curl -sS -X POST "https://<project-ref>.supabase.co/rest/v1/rpc/cleanup_old_messages" \
    -H "apikey: <service-role-key>" \
    -H "Authorization: Bearer <service-role-key>" \
    -H "Content-Type: application/json" \
    -d '{"p_retention_days": 30}'
  ```

- 같은 동작을 SQL 직접 실행으로 할 수도 있다(대시보드 `service_role`):

  ```sql
  delete from public.messages
  where created_at < now() - interval '30 days';
  ```

- Worker 구현은 아직 저장소에 없다. cron은 이 RPC 호출(또는 위 `DELETE`)과 `health` 1행 조회(7일 일시정지 방지)를 함께 수행하도록 연결하면 된다.

## 검증 범위 (2027-01-02)

- **검증함**: `schema.sql`(68 statements)·`seed.sql`을 PostgreSQL 문법 파서(`pglast`)로 파싱하고, 임베디드 PostgreSQL 16.2 서버에서 Supabase 역할(`anon`·`authenticated`·`service_role`, `service_role`은 `BYPASSRLS`)과 `auth.users`·`auth.uid()`를 스텁으로 만든 뒤 실제 실행했다(자동 검증 63개 항목 통과).
  - `schema.sql`·`seed.sql` 각각 2회 연속 실행(멱등성) 성공, 재실행 후 기존 행 유지.
  - 초대방·멤버십: 소유자는 멤버 추가·삭제·조회, 멤버는 자기 행만 조회하며 초대방·메시지 읽기/쓰기·본인 글 수정 가능, 멤버 제거 후 즉시 접근 차단, 재초대 시 복구, 비멤버는 초대방 조회·글쓰기·멤버 자가 추가 차단, 다른 사람 명의 글쓰기·비멤버 초대방으로 글 이동 차단. 모든 정책 질의가 재귀 오류 없이 동작.
  - 방 삭제: 방 소유자만 `rooms` `DELETE` 가능, 삭제 시 `room_members`·`messages` cascade 삭제. 소유자가 아닌 사용자의 방 수정·삭제 차단.
  - 보관 정리: `cleanup_old_messages(30)`이 30일 초과 메시지만 삭제하고 최근 메시지는 유지, `0`·`366`·`null` 거부, 기본값 `30` 동작, `service_role`만 실행 가능(`anon`·`authenticated` 거부), `anon`은 `room_members` 테이블 권한 없음.
  - 기존 검증 유지: `anon`은 공개 행만 읽음, `authenticated`는 본인 소유 행만 쓰기·수정·삭제, `service_status`·`health`에 `authenticated`/`anon` 쓰기 차단, `service_role` 쓰기 허용, 제약(빈 `display_name`, 2000자 초과 `body`, `https://`가 아닌 `status_url`) 차단.
- **미검증(실서버 필요)**: 실제 Supabase 프로젝트·PostgREST API·Auth JWT 클레임(`request.jwt.claims`)·Realtime·Cloudflare Worker 6시간 cron·실제 `service_role` 키 동작. 스텁은 `auth.uid()`를 `request.jwt.claim.sub` 설정값으로 흉내 냈으므로 Supabase Auth 실제 클레임과는 다를 수 있고, Worker cron은 아직 저장소에 구현이 없다.
