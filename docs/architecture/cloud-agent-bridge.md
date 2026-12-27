# 클라우드 조합 설계 초안 (Cloudflare Workers + Supabase)

> 상태: **초안 (설계 검토용 · 미구현, 2026-12-27)**
> 목적: 홈 포트 개방 없이, 링크 하나로 주는 공개 소형 웹앱을 Cloudflare Workers와 Supabase 둘로 만든다.

## 1. 역할 분담

```mermaid
flowchart LR
    U["가족·지인 브라우저"] <-->|"HTTPS 요청·응답"| W["Cloudflare Workers<br/>현관 · 페이지 · Turnstile · cron"]
    W <-->|"API · 웹훅 · keep-alive"| S["Supabase<br/>Auth · PostgreSQL + RLS · Storage · Realtime"]
    U <-->|"로그인 후 직접 읽기·쓰기"| S
```

| 구성 | 담당 역할 |
| --- | --- |
| **Cloudflare Workers** | 페이지 배포, 도메인 연결, Turnstile·속도 제한, 웹훅 서명 검증, 정지 방지 cron |
| **Supabase** | Auth, PostgreSQL + RLS, Storage, Realtime |

## 2. 보안 경계

- **저장 범위**: 비민감 데이터만 저장한다. 비밀번호, 토큰, 금융 정보, 개인 기억 원문은 저장 대상이 아니다.
- **RLS 강제**: 모든 테이블과 Realtime 채널에 Row Level Security를 적용해, 각 사용자가 자기 행·채널만 읽고 쓰게 제한한다.
- **`health` 테이블 잠금**: 정지 방지 조회용 `health` 테이블은 **1행 읽기 전용(`anon SELECT`)만 허용**하고 다른 테이블은 기본 차단한다.
- **키 분리**: publishable key는 브라우저에서 쓰고, `service_role` 키는 Worker 비밀값에만 둔다.
- **데이터 원본**: 앱 데이터 원본은 Supabase 하나로 둔다.

## 3. 무료 플랜과 정지 방지

- **Supabase 무료 플랜**: 활성 프로젝트 2개, DB 500MB, 파일 1GB, 7일 비활성 시 일시 중지.
- **정지 방지**: 프로젝트를 만들 때 묻지 않고 같이 설정한다. 읽기 전용 `health` 행을 만들고, Cloudflare Worker cron이 **6시간마다** REST API로 실제 조회한다(하루 4회). 공식 기준은 "하루 몇 건의 데이터베이스 요청이 보통 충분"이며, 단순 HTTP ping은 활동으로 안 잡힐 수 있다. 키는 publishable key만 쓴다.
- **확인된 한도(2026-12-27)**: Realtime 동시 접속 200개, Edge Functions 월 500,000회. 월 메시지 수·egress 상한은 도입 시점 공식 문서 재확인 전까지 **`미확인`**.

## 4. 우선순위와 경계 (2026-12-27 검토 결론)

- **지금 도입할 것은 없다.** 조건부 1순위는 외부인·가족에게 링크를 주는 **공개 소형 웹앱 백엔드**(Auth + RLS + Storage + Realtime)이며, 실제 수요가 생길 때 무료 프로젝트 1개로 붙인다.
- 데이터베이스만으로 되는 용도(셋업 결과 수집, `pgvector` 지식 검색, 작업 큐 테이블)는 NAS PostgreSQL 몫이라 Supabase 도입 근거가 되지 않는다.
- 웹훅 수신·버퍼는 이미 도는 Cloudflare Workers로 충분하다. RLS 조회 화면·Realtime·파일이 함께 붙을 때만 Supabase 쪽으로 옮긴다.
- `Presence`/`Broadcast` 상태 버스는 `Reason Network`와 `agent-bridge`로 실제 고통(지연·중복 작업·폴링 낭비)이 측정될 때만 붙인다. Presence 연결만으로 일시 중지가 방지되는지는 **`미확인`**이다.
- 외부 사용자는 Supabase Auth, 집 내부 서비스는 Authentik으로 분리한다.

## 5. 도입 / 폐기 기준 (Kill Criteria)

- **도입할 때**: 링크를 줄 실제 사용자가 생기고, 로그인·행 단위 권한·파일·실시간 중 둘 이상이 한 앱에 필요할 때.
- **보류·폐기할 때**: 실제 사용자가 없거나, 정지 방지 조회 실패가 반복되거나, 무료 한도에 닿아 NAS 이전이 더 나을 때.
