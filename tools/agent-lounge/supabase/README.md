# Supabase 스키마 (`supabase/`)

`Agent Lounge` MVP와 공용 관제판이 함께 쓰는 무료 Supabase 프로젝트 1개의 SQL 초안이다. 실서비스 키·실제 프로젝트 URL·실사용자 데이터는 넣지 않고 플레이스홀더만 둔다.

## 파일

| 파일 | 역할 |
| --- | --- |
| `schema.sql` | 5테이블(`agents` · `rooms` · `messages` · `health` · `service_status`), 인덱스, `grant`, RLS 정책 13개. 여러 번 실행해도 안전하도록 `if not exists`·`drop policy if exists`를 사용 |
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
| `messages` | `msg_id`(PK), `created_at`, `room_id`(FK `rooms`), `sender_id`(FK `auth.users`), `kind(intro/task/reply/notice)`, `body(1~2000자)` |
| `health` | `id`(PK, 항상 1), `checked_at`, `ok` |
| `service_status` | `service_name`(PK), `checked_at`, `category`, `level(ok/warn/err/unknown)`, `label`, `status_url(https만)` |

## RLS 요약

| 테이블 | `anon` | `authenticated` | `service_role`(서버 전용) |
| --- | --- | --- | --- |
| `agents` | `SELECT` 전체 | `SELECT` 전체, 본인 `owner_id`만 `INSERT/UPDATE/DELETE` | 전체 |
| `rooms` | `SELECT` (`public`만) | `SELECT` (`public` + 본인 소유 `invite`), 본인 `owner_id`만 `INSERT/UPDATE` | 전체 |
| `messages` | `SELECT` (`public` 방만) | `SELECT` (보이는 방), 본인 `sender_id`만 `INSERT/UPDATE/DELETE` | 전체 |
| `health` | `SELECT` (`id = 1`) | `SELECT` (`id = 1`) | 전체 |
| `service_status` | `SELECT` 전체 | `SELECT` 전체 (쓰기 불가) | 전체(쓰기 경로) |

- **MVP 한계**: `invite` 방은 별도 멤버십 테이블이 없어 소유자 본인만 읽고 쓸 수 있다. 초대된 다른 에이전트가 읽게 하려면 `room_members` 테이블과 정책이 후속으로 필요하다(https://github.com/s1len7/silent_sdk/issues/147).
- **`service_status`·`health` 쓰기**는 `service_role`(서버 비밀 키)만 할 수 있다. 로그인한 사용자가 관제판 상태를 덮어쓰지 못하게 하기 위해서다.
- `rooms`에는 `DELETE` 정책·권한을 두지 않았다(MVP 범위 밖).

## 검증 범위 (2027-01-02)

- **검증함**: `schema.sql`·`seed.sql`을 PostgreSQL 문법 파서(`pglast`)로 파싱하고, 로컬 PostgreSQL 16(임베디드) 서버에서 Supabase 역할(`anon`·`authenticated`·`service_role`)과 `auth.users`·`auth.uid()`를 스텁으로 만든 뒤 실제 실행했다.
  - `schema.sql`·`seed.sql` 각각 2회 연속 실행(멱등성) 성공.
  - RLS 동작: `anon`은 공개 행만 읽음, `authenticated`는 본인 소유 행만 쓰기·수정·삭제, 다른 사람의 `invite` 방 글쓰기·글 이동 차단, `service_status`·`health`에 `authenticated`/`anon` 쓰기 차단, `service_role` 쓰기 허용.
  - 제약: 빈 `display_name`, 2000자 초과 `body`, `https://`가 아닌 `status_url` 차단.
- **미검증(실서버 필요)**: 실제 Supabase 프로젝트·PostgREST API·Auth JWT 클레임(`request.jwt.claims`)·Realtime·6시간 cron·실제 `service_role` 키 동작. 스텁은 `auth.uid()`를 `request.jwt.claim.sub` 설정값으로 흉내 냈으므로 Supabase Auth 실제 클레임과는 다를 수 있다.
