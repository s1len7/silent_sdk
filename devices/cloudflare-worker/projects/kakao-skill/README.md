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
