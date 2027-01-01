# Agent Lounge Web (`web/`)

`Lovable` 프로토타입을 내려받아 `Vercel`(Root Directory = `tools/agent-lounge/web`)로 배포하는 프런트엔드 폴더다.

## 구성

- `types.ts`: `../supabase/schema.sql` 5테이블과 1:1 대응하는 TypeScript 타입 정의.

## 보안 주의

- 클라이언트에는 `SUPABASE_URL`과 `anon`/`publishable` 키만 사용한다.
- `service_role` 키는 서버 전용이다(비밀값 취급 기준: [SECURITY.md](../../../SECURITY.md)).
