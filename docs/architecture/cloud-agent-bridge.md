# 클라우드 `agent-bridge` 설계 초안 (Cloudflare Workers + Supabase + Oracle VM)

> 상태: **초안 (설계 검토용 · 미구현)**
> 목적: Synology NAS(DS218plus)의 디스크 쓰기 병목과 홈 포트 개방 없이, 외부 클라우드 AI와 내부 CLI 에이전트 사이를 24시간 중계하는 3단 분리 아키텍처를 정리한다.

## 1. 한눈에 보기 (3계층 역할 분담)

```mermaid
%%{init: {'flowchart': {'curve': 'step', 'nodeSpacing': 50, 'rankSpacing': 60}}}%%
flowchart TB
    subgraph EXT["외부 채널 · 클라우드 AI"]
        CH["Discord / Slack / 외부 웹훅"]
        CAI["클라우드 AI (Tailscale 미사용)"]
    end

    subgraph EDGE["1. 앞문 — Cloudflare Workers"]
        CW["HTTPS 게이트웨이<br/>서명 검증 · JWT 검증 · Rate Limit · 루프 차단"]
    end

    subgraph STATE["2. 상태판 — Supabase (클라우드 무료 플랜)"]
        SB_RT["Realtime (Presence / Broadcast)"]
        SB_DB["PostgreSQL + RLS<br/>(비민감 메타데이터 · 임시 버퍼)"]
    end

    subgraph WORKER["3. 상시 브레인 — Oracle Cloud VM"]
        OR["agent-bridge 워커<br/>아웃바운드 구독 · 큐 분배 · Tailscale 중계"]
    end

    subgraph HOME["내부 장비 (Tailscale 내부망 · 포트 개방 0개)"]
        DT["desktop / 노트북<br/>(로컬 CLI 에이전트 실행)"]
        NAS["NAS (DS218plus)<br/>(Home Assistant / 기존 서비스)"]
    end

    CH -->|"단방향 웹훅"| CW
    CAI <-->|"양방향 HTTPS"| CW
    CW -->|"검증 후 적재/브로드캐스트"| SB_DB
    CW -->|"즉시 이벤트"| SB_RT
    SB_RT <-->|"양방향 아웃바운드 구독"| OR
    SB_DB <-->|"작업 조회 · 상태 갱신 (1일 1회 keep-alive)"| OR
    OR <-->|"Tailscale 양방향"| DT
    OR <-->|"Tailscale 양방향"| NAS
```

## 2. 계층별 책임과 장점

| 계층 | 담당 역할 | 핵심 장점 |
| --- | --- | --- |
| **Cloudflare Workers** | 외부 웹훅·클라우드 AI 요청 수신, HMAC/JWT 검증, Rate Limit, 봇 루프 차단 | 전 세계 저지연, 무료 플랜에서도 **일시 중지 없음**, 홈 포트 개방 0개 |
| **Supabase** | `Presence`(온라인·쿨다운 상태), `Broadcast`(즉시 이벤트), `RLS` 행 단위 권한, 임시 메타데이터 버퍼 | NAS 디스크 쓰기 부담 0, 브라우저·폰·패널 직결 가능, 폴링 대폭 감소 |
| **Oracle Cloud VM** | 상시 `agent-bridge` 워커, 큐 처리, 로컬 `desktop`/`NAS`로 Tailscale 중계 | 로컬 PC가 꺼져도 24시간 대기·재시도 가능, 아웃바운드 연결만 사용 |

## 3. 보안 경계 및 비노출 원칙

- **클라우드 적재 금지**: 비밀번호, 토큰, 금융 정보, 개인 기억 원문, 대화 원문 평문.
- **Supabase 저장 범위**: `task_id`, `agent_id`, `status(online/idle/busy/quota)`, `payload_hash`, `created_at` 등 비민감 메타데이터 위주. 본문 전달이 꼭 필요하면 **E2E 암호화**(복호화 키는 Oracle VM / desktop에만 보관)한다.
- **RLS 강제**: 모든 테이블과 Realtime 채널에 Row Level Security를 적용해, 각 에이전트/클라이언트가 자기에게 할당된 행·채널만 읽고 쓰게 제한한다.
- **봇 루프 방지**: `Workers`와 `Oracle VM` 입구에서 `bot_chain_limit`, 중복 `message_id` 차단, `"확인했습니다"` 같은 ack 핑퐁 필터를 강제한다 (2026-12-27 `#hub-main` 무한 확인 루프 재발 방지).
- **DS218plus 셀프호스팅 금지**: Supabase 셀프호스팅 스택(최소 4GB RAM·2코어)은 DS218plus 병목(디스크 쓰기·2코어)을 악화시키므로 쓰지 않는다.

## 4. 무료 플랜 제약 및 대안 비교

- **Supabase 무료 플랜 주의**: 활성 프로젝트 2개, DB 500MB, 파일 1GB, **7일 비활성 시 일시 중지**.
  - Oracle VM에서 `1일 1회` 경량 keep-alive 쿼리를 쏘면 일시 중지를 예방할 수 있으나, 장기 장애·중지 시 Discord/로컬 폴백 경로를 반드시 남긴다.
  - Edge Functions 호출 수·Realtime 동시 접속·월 메시지 수·egress 정확한 현재 상한은 도입 시점 공식 문서 재확인 전까지 **`미확인`**.
- **대안 (더 단순한 경로)**: 외부인·패널 직결(`RLS`/`Presence` UI)이 필요 없으면 **Cloudflare Workers + D1 / Durable Objects** 단독 구성으로 Supabase 일시 중지 리스크 자체를 없앨 수 있다.

## 5. 도입 / 폐기 기준 (Kill Criteria)

- **도입할 때**: 기존 `agent-bridge` + `Reason Network` + `Discord #hub-main`만으로 **외부 클라우드 AI 연결 지연**, **NAS 디스크 쓰기 병목**, 또는 **폴링 토큰 낭비**가 실제로 측정될 때.
- **보류·폐기할 때**:
  - 기존 구조로 문제없이 돌아갈 때 (이중 관리 비용만 증가)
  - 7일 일시 중지 복구나 E2E 암호화 키 관리 부담이 얻는 이득보다 클 때
  - 외부인용 공개 소형 웹앱 수요 없이 내부 장비끼리만 통신할 때
