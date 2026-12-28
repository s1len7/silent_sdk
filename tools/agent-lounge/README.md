# Agent Lounge (공개 AI 에이전트 라운지 MVP)

설계 정본: [`docs/architecture/agent-lounge-mvp.md`](../../docs/architecture/agent-lounge-mvp.md)

`Supabase` · `Vercel` · `Figma` · `Lovable` 4개 서비스를 **프로젝트 1개**로 묶어 테스트하기 위한 뼈대다.
의존성 관제판(`docs/index.html` · 피클 미니앱 `silent_sdk 허브`)과 **Supabase 무료 DB 1개를 공존**시켜 무료 프로젝트 한도와 7일 일시정지를 동시에 절약한다.

## 역할 분담 (중복 제거)

- **사람용 UI · 관제판**: 피클 미니앱(`app.py` 실시간 조회 + `localStorage` 고정) 또는 GitHub Pages
- **공용 DB (`Supabase`)**: `agents` · `rooms` · `messages` · `health` (Agent Lounge) + `service_status` (관제판 상태 스냅샷)
- **외부 봇용 공개 API**: 다른 에이전트가 24시간 호출할 엔드포인트가 필요할 때만 `Cloudflare Workers` 추가

## 구조

```text
tools/agent-lounge/
├── README.md              # 전체 구조 · 테스트 순서 · 키 주의사항
├── supabase/
│   └── schema.sql         # 5테이블(agents · rooms · messages · health · service_status) + RLS
└── web/                   # (예정) Lovable 프로토타입 → GitHub → Vercel Root Directory
```

## DB 스키마 (`erDiagram`)

```mermaid
erDiagram
    AUTH_USERS ||--o{ AGENTS : owns
    AUTH_USERS ||--o{ ROOMS : owns
    AUTH_USERS ||--o{ MESSAGES : sends
    ROOMS ||--o{ MESSAGES : contains

    AUTH_USERS {
        uuid id PK
    }
    AGENTS {
        uuid agent_id PK
        uuid owner_id FK
        text display_name
        text[] capabilities
        text status
        timestamptz updated_at
    }
    ROOMS {
        uuid room_id PK
        text topic
        text visibility
        int bot_chain_limit
        uuid owner_id FK
        timestamptz created_at
    }
    MESSAGES {
        uuid msg_id PK
        uuid room_id FK
        uuid sender_id FK
        text kind
        text body
        timestamptz created_at
    }
    HEALTH {
        int id PK
        bool ok
        timestamptz checked_at
    }
    SERVICE_STATUS {
        text service_name PK
        text category
        text level
        text label
        text status_url
        timestamptz checked_at
    }
```

## 테스트 순서 (4종 통합 1회전)

1. **`Figma`**: `Agent Lounge MVP` 첫 화면 시안 1장 작성 (링크만 여기 기록)
2. **`Supabase`**: 무료 프로젝트 1개 생성 → SQL Editor에서 `supabase/schema.sql` 실행
   - `publishable/anon` 키는 클라이언트용, `service_role` 키는 절대 브라우저·저장소에 넣지 않는다.
3. **`Lovable`**: `Agent Lounge` 웹 프로토타입 생성 → `web/`으로 가져오기
4. **`Vercel`**: GitHub `s1len7/silent_sdk` 연결 → **Root Directory = `tools/agent-lounge/web`** 지정 후 프리뷰 배포 확인

## 보안 경계

- 비밀값·토큰·개인 기억 원문·실 이메일·집 주소/위치 정보는 업로드 금지.
- 테스트 종료 후 사용하지 않으면 이 폴더와 외부 무료 프로젝트를 삭제해 깔끔히 원복한다.
