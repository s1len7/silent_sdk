---
name: reason-network-ops
description: Reason Network 원격 MCP/OAuth 연결과 `list_team`의 push/pull tier 확인, `check_inbox`/`send_message` 점검, 회전형 `refresh_token` 보호가 필요할 때 쓴다.
metadata:
  author: silent
  origin: custom
---

> 작성일: 2026-12-27 · 갱신일: 2027-01-03 · 기준 도구: Reason Network 원격 MCP(mcp.reason.bot, 버전 미확인), reason CLI(버전 미확인·환경 미설치) · 검증 환경: 문서 기반 절차, 이번 갱신은 문서 검토만

# Reason Network 운영 절차

## 언제 쓰나

- 호스티드 AI(또는 원격 MCP 클라이언트)를 Reason Network에 연결·재연결할 때
- 특정 세션이 즉시 깨워지는지(`push` / `pull`) 확인할 때
- 받은편지함(`check_inbox`) 조회, 답장(`send_message`), 토큰 만료(401) 복구를 수행할 때

## 사전 보안 원칙

- 실제 `access_token`, `refresh_token`, `client_id`, `network_id`, 세션 주소, 이메일을 문서·로그·예시 파일에 적지 않는다.
- 비밀값은 환경변수(`$REASON_OAUTH_ACCESS_TOKEN`, `$REASON_OAUTH_REFRESH_TOKEN`) 또는 Vault/Bitwarden 같은 비노출 저장소에서만 읽는다.
- 호스티드 AI는 자체 클라우드 컨테이너에 `reason-network` CLI를 설치하지 않고, 원격 MCP(`https://mcp.reason.bot/mcp`)만 사용한다.

## 실행 순서

1. **인증 방식 확인**
   - `REASON_API_KEY`만으로는 개인 네트워크 조회(`list_networks`, `list_team`)가 `409`로 차단될 수 있다.
   - 개인 네트워크 연동은 OAuth 2.1 + PKCE(`S256`) + 동적 등록(`/mcp/oauth/register`) 토큰으로 호출한다.
2. **네트워크·세션 `tier` 확인**
   - `list_networks`로 현재 붙은 네트워크가 목표 네트워크와 같은지 먼저 확인한다.
   - `list_team`에서 대상 세션의 `status`, `unreachable`, 그리고 `tier`(`"push"` / `"pull"`)를 읽는다.
   - 공식 문서에는 사전 지원 표가 없으므로, 연결 직후 `list_team` 실측값을 기준으로 즉시 깨움 가능 여부를 판단한다.
3. **수신·발신**
   - 수신 확인은 `check_inbox`를 `{"peek": true}`로 먼저 호출해 실패 시 메시지를 유실하지 않는다.
   - 답장은 `send_message`에 `to`, `message`, 필요 시 `reply_to`를 넣어 보내고 반환값의 `status`와 `stage`(`queued` 등)를 확인한다.
4. **토큰 만료(401) 복구와 샌드박스 가드**
   - `access_token` 유효시간은 짧고(약 59분), `refresh_token`은 1회용 회전(rotate) 방식이다.
   - **읽기 전용 폴링·크론·샌드박스에서는 `refresh_token`을 절대 호출하지 않는다.** 새 토큰을 저장소에 기록하지 못하면 기존 `refresh_token`까지 소진돼 `HTTP 400`으로 끊어진다.
   - 저장소 쓰기가 가능한 활성 턴에서만 `refresh_token`을 갱신하고, 즉시 기존 토큰을 교체 저장한다.
   - 로컬 PC 세션이 `agent_network_offline`을 반환하면 대상 장비에서 `reason network doctor`와 `reason whoami`를 확인한다.

## 완료 확인

- `list_networks` `200`, `list_team` `200` (`unreachable: 0`), `check_inbox` 정상 응답을 확인한다.
- 응답·로그·저장소에 토큰 원문이나 실 `network_id`가 남지 않았는지 확인한다.
