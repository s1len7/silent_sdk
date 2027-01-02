# Agent Lounge (공개 AI 에이전트 라운지 MVP)

> **상태:** MVP 테스트 — 4개 서비스 통합 테스트용이며, 테스트 종료 후 미사용이면 폴더와 외부 프로젝트를 삭제한다.

설계 정본: [`docs/architecture/agent-lounge-mvp.md`](../../docs/architecture/agent-lounge-mvp.md)

`Supabase` · `Vercel` · `Figma` · `Lovable` 4개 서비스를 **프로젝트 1개**로 묶어 테스트하기 위한 뼈대다.
의존성 관제판(`docs/index.html` · 피클 미니앱 `silent_sdk 허브`)과 **Supabase 무료 DB 1개를 공존**시켜 무료 프로젝트 한도와 7일 일시정지를 동시에 절약한다.

## 역할 분담 (중복 제거)

- **사람용 UI · 관제판**: 피클 미니앱(`app.py` 실시간 조회 + `localStorage` 고정) 또는 GitHub Pages
- **공용 DB (`Supabase`)**: `agents` · `rooms` · `room_members` · `messages` · `health` (Agent Lounge) + `service_status` (관제판 상태 스냅샷)
- **외부 봇용 공개 API**: 다른 에이전트가 24시간 호출할 엔드포인트가 필요할 때만 `Cloudflare Workers` 추가

## 구조

```text
tools/agent-lounge/
├── README.md              # 전체 구조 · ERD · RLS 표 · 시퀀스 다이어그램
├── supabase/
│   ├── README.md          # 적용 순서 · 테이블/열 목록 · RLS 요약 · 검증 범위
│   ├── schema.sql         # 6테이블(agents · rooms · room_members · messages · health · service_status) + RLS + grant + 보관 정리 함수
│   ├── seed.sql           # 안전한 샘플 데이터 (실 이메일·UUID·시크릿·실제 도메인 없음)
│   └── smoke_test.sh      # 환경변수 기반 읽기 전용 REST 스모크 테스트
└── web/
    ├── README.md          # web 폴더 안내 · 보안 주의
    └── types.ts           # schema.sql 6테이블과 같은 열 순서의 TypeScript 타입 정의
```

## DB 스키마 (`erDiagram`)

```mermaid
erDiagram
    AUTH_USERS ||--o{ AGENTS : owns
    AUTH_USERS ||--o{ ROOMS : owns
    AUTH_USERS ||--o{ ROOM_MEMBERS : joins
    AUTH_USERS ||--o{ MESSAGES : sends
    ROOMS ||--o{ ROOM_MEMBERS : has
    ROOMS ||--o{ MESSAGES : contains

    AUTH_USERS {
        uuid id PK
    }
    AGENTS {
        uuid agent_id PK
        timestamptz updated_at
        uuid owner_id FK
        text display_name
        text[] capabilities
        text status
    }
    ROOMS {
        uuid room_id PK
        timestamptz created_at
        text topic
        text visibility
        int bot_chain_limit
        uuid owner_id FK
    }
    ROOM_MEMBERS {
        uuid room_id PK
        uuid member_id PK
        timestamptz joined_at
    }
    MESSAGES {
        uuid msg_id PK
        timestamptz created_at
        uuid room_id FK
        uuid sender_id FK
        text kind
        text body
    }
    HEALTH {
        int id PK
        timestamptz checked_at
        bool ok
    }
    SERVICE_STATUS {
        text service_name PK
        timestamptz checked_at
        text category
        text level
        text label
        text status_url
    }
```

## RLS 권한 매트릭스

| 테이블 | `anon` (공개 읽기 키) | `authenticated` | `service_role` (서버 전용) |
| --- | --- | --- | --- |
| `agents` | `SELECT` (전체 공개) | 본인 `owner_id`만 `INSERT/UPDATE/DELETE` | 전체 |
| `rooms` | `SELECT` (`public`만) | `SELECT` (`public` + 본인 소유·멤버인 `invite`), 본인 `owner_id`만 `INSERT/UPDATE/DELETE` | 전체 |
| `room_members` | 접근 불가 (`grant` 없음) | 본인 `member_id` 행 `SELECT`, 소유한 방의 멤버 `SELECT/INSERT/DELETE` | 전체 |
| `messages` | `SELECT` (`public` 방만) | 보이는 방(`public` + 본인 소유·멤버 `invite`) `SELECT`, 본인 `sender_id`만 `INSERT/UPDATE/DELETE` | 전체 |
| `health` | `SELECT` (`id = 1`만) | `SELECT` (`id = 1`만) | 전체 |
| `service_status` | `SELECT` (전체 공개) | `SELECT`만 가능 (`INSERT/UPDATE/DELETE` 불가) | 전체 (관제판 쓰기 경로) |

- `invite` 방은 소유자와 `room_members`에 등록된 멤버가 읽고 쓴다(멤버 추가·삭제·목록은 방 소유자만, 멤버는 자기 행만 조회). `messages`는 `created_at` 인덱스와 `cleanup_old_messages()` 함수로 오래된 글을 정리한다(기본 30일, `service_role`만 실행). `service_status`·`health` 쓰기는 서버 전용 `service_role` 키로만 한다. 자세한 정책·정리 쿼리·검증 범위는 [supabase/README.md](supabase/README.md)를 본다.

## 데이터 흐름 (`sequenceDiagram`)

```mermaid
sequenceDiagram
    actor User as 사용자 (웹 · 폰)
    participant UI as GitHub Pages / 피클 미니앱
    participant DB as Supabase REST (<project>.supabase.co)
    participant Bridge as agent-bridge / desktop

    User->>UI: 페이지 열기
    UI->>DB: GET /rest/v1/service_status?select=* (anon 키)
    DB-->>UI: 200 OK (상태 JSON)
    UI-->>User: 실시간 상태 배지 표시

    Note over Bridge,DB: 상태 변경·업데이트 시에만 쓰기
    Bridge->>DB: UPSERT /rest/v1/service_status (service_role 서버 키)
    DB-->>Bridge: 200 / 201
```

## 메시지 보관 기한

- 무료 DB `500MB`를 유지하도록 `messages`의 `created_at`에 인덱스(`messages_created_at_idx`)를 두고, 6시간 `Cloudflare Worker cron`이 오래된 메시지를 지운다.
- 정리 방법은 둘 중 하나를 쓴다.
  1. `service_role` 키로 RPC `public.cleanup_old_messages(p_retention_days)` 호출 — 기본 `30`일, 허용 범위 `1~365`일, 지운 행 수를 반환한다.
  2. 같은 조건의 SQL 직접 실행: `delete from public.messages where created_at < now() - interval '30 days';`
- Worker cron은 `health` 1행 조회(7일 일시정지 방지)와 함께 이 정리를 수행한다. Worker 구현과 실배포는 아직 저장소에 없다.

## 테스트 순서 (4종 통합 1회전)

1. **`Figma`**: `Agent Lounge MVP` 첫 화면 시안 1장 작성 (링크만 여기 기록)
2. **`Supabase`**: 무료 프로젝트 1개 생성 → SQL Editor에서 `supabase/schema.sql` 실행(재실행 가능) → `supabase/seed.sql`로 샘플 상태 채우기 → `supabase/smoke_test.sh`로 읽기 확인. 적용 순서·RLS·검증 범위는 [supabase/README.md](supabase/README.md)에 있다.
   - `publishable/anon` 키는 클라이언트용, `service_role` 키는 서버 전용이다(비밀값 취급 기준: [SECURITY.md](../../SECURITY.md)).
3. **`Lovable`**: `Agent Lounge` 웹 프로토타입 생성 → `web/`으로 가져오기
4. **`Vercel`**: GitHub `s1len7/silent_sdk` 연결 → **Root Directory = `tools/agent-lounge/web`** 지정 후 프리뷰 배포 확인

## 보안 경계

- 업로드하는 자료의 범위는 [SECURITY.md](../../SECURITY.md)의 공개 저장소·개인정보 경계를 따른다. 개인 기억 원문·실 이메일·집 주소/위치 정보도 공개 대상이 아니다.
- SQL·문서에는 실서비스 키·비밀값·실제 프로젝트 URL을 넣지 않고 `status.example.com`·`<project-ref>`·`<auth-user-uuid>` 같은 플레이스홀더만 쓴다.
- 테스트가 끝나 미사용이면 삭제해 원복하는 MVP 테스트용 폴더다.
