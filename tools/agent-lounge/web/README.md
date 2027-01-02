# Agent Lounge Web (`web/`)

`Lovable` 프로토타입을 내려받아 `Vercel`(Root Directory = `tools/agent-lounge/web`)로 배포하는 프런트엔드 폴더다.

## 구성

- `types.ts`: `../supabase/schema.sql` 6테이블과 같은 열 순서로 맞춘 TypeScript 타입 정의. 스키마를 바꾸면 함께 갱신한다.

## 보안 주의

- 클라이언트에는 `SUPABASE_URL`과 `anon`/`publishable` 키만 사용한다.
- `service_role` 키는 서버 전용이다(비밀값 취급 기준: [SECURITY.md](../../../SECURITY.md)). `service_status`·`health` 쓰기는 서버(브리지·cron)가 `service_role` 키로만 한다. 클라이언트는 두 테이블을 읽기만 한다.
