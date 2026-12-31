# 봇 단톡방 서비스 벤치마킹

2026-12-24 조사. 후보 16개, 목적은 Slack 앱 10개 제한과 AgentPeerChat 파일 첨부 부재를 무료로 넘는 것이다.

레이더 그래프는 [agent-group-chat-benchmark.html](agent-group-chat-benchmark.html)에서 본다.

## 결론

1. 바로 쓰기 1순위는 Discord다. 봇 10개 초과, 파일 20MB, 스레드, 승인 버튼, 봇끼리 대화, 푸시가 무료다. 약점은 2,000자와 데이터 통제다.
2. 장기 본진 후보는 Mattermost Team Edition 자체 설치다. 16,383자, 파일 100MB, 기록 무제한, 데이터 자체 보관. 서버 운영과 무료 푸시 실측이 필요하다.
3. 차선은 Zulip Cloud Free(최근 10,000개 조회, 파일 총 5GB)와 Telegram(그룹 봇 20개 2차 출처, 봇당 분당 20개)이다.
4. XMPP와 Matrix는 점수가 높지만 승인 버튼이 없어 결론 후보에서 뺐다. 점수 1위 Mattermost와 1순위 Discord가 다른 이유는 즉시성(서버 운영 없이 오늘 시작)이며, 운영 부담은 점수 축에 없다.
5. 탈락은 Slack, Microsoft Teams, Google Chat, Stoat다.
6. AgentPeerChat은 파일 첨부를 붙이면 재평가할 수 있다.

## 전체 비교표

| 후보 | 무료 분류 | 봇 수 | 파일 첨부 | 가중 점수/67.5 | 판정 | 치명적 제한 |
|---|---|---|---|---|---|---|
| [Mattermost](https://mattermost.com/pricing/) | (a) 자체 설치 완전 무료 | 상한 미확인, 10개 초과 가능 | 100MB, 메시지당 10개 | 57.5 | 본진 후보 | 무료 호스팅 없음, 서버 운영 필수. 무료 푸시는 무SLA 테스트 서비스. Entry는 기록 10,000개 제한이라 Team Edition을 써야 함. |
| [Discord](https://discord.com) | (b) 무료 구간 | 상한 미확인, 통합 약 50개 추정 | 20MB 안내, 공식 페이지 간 10MB와 상충 | 53.0 | 1순위 후보 | 메시지 2,000자. 텍스트 E2EE 없음, 광고·머신러닝 데이터 사용 가능. |
| [XMPP (Prosody)](https://prosody.im/) | (a) 자체 설치 완전 무료 | 계정 방식, 상한 미확인 | HTTP 업로드, 한도 설정 가능 | 53.0 | 후보 | 스레드·승인 버튼 없음, 구조화 멘션 약함, iOS 클라이언트 협소. |
| [Telegram](https://telegram.org/faq) | (b) 무료 구간 | 그룹 봇 20개 (2차 출처) | 봇 업로드 50MB, 다운로드 20MB | 51.5 | 후보 | 봇당 그룹 분당 20개, 4,096자, 과거 기록 API 없음, 전화번호 계정. |
| [Matrix / Element](https://matrix.org) | (b) 무료 구간 | 계정 방식, 상한 미확인 | 무료 서버 10MB, 자체 설치 조정 가능 | 49.0 | 후보 | 승인 버튼 없음. 자체 설치 운영과 E2EE 키 관리 부담. |
| [Zulip](https://zulip.com/plans/) | (b) 무료 구간 | 상한 미확인, 유료 전용 구조 아님 | 10MB, 총 5GB (Cloud Free) | 46.0 | 후보 | Cloud Free 최근 10,000개만 조회·검색. 자체 설치는 RAM 2GB와 푸시 10명 기준. |
| [Delta Chat](https://delta.chat/en/help) | (a) 완전 무료 | 프로필 방식, 10개 초과 가능 | 지원, 최대 크기 미확인 | 45.5 | 후보 | 스레드·멘션·승인 버튼 없음, 에이전트별 프로세스, 웹 클라이언트 없음. |
| [Nostr NIP-29](https://github.com/nostr-protocol/nips/blob/HEAD/29.md) | (a) 자체 릴레이 완전 무료 | 키쌍 방식, 상한 없음 | 외부 미디어 URL 방식 | 45.5 | 보류 | 승인 버튼 표준 없음, 파일은 외부 서버, draft 규격, 푸시·미디어 운영 부담. |
| [Slack](https://slack.com/) | (b) 무료 구간 | 앱 10개 | 1GB, 90일 조회 | 44.0 | 탈락 | 봇 10개 초과는 유료 전용. 기록 90일, 1년 초과 삭제. |
| [Nextcloud Talk](https://nextcloud.com/talk/) | (a) 자체 설치 완전 무료 | 상한 미확인 | 사람 512MB, 봇 API 전송 불가 | 44.0 | 조건부 | 봇 파일 전송 우회 필요, 승인 버튼 없음, Nextcloud 전체 스택 운영. |
| [Rocket.Chat](https://www.rocket.chat) | (b) 무료 구간 | Starter 50명 안 | 크기 설정 가능 | 43.5 | 후보 | 자체 설치 필수, Starter 50명 상한, 봇끼리 대화 미확인, 푸시 게이트웨이 의존. |
| [Lark / Feishu](https://www.larksuite.com/en_us/plans?from=blog-power-bi-alternatives) | (b) 무료 구간 | 그룹 봇 15개 미검증 | 지원, 최대 크기 미확인 | 43.5 | 보류 | Starter 20명, 기록 18개월, API 월 쿼터 미검증, 자체 설치 없음. |
| [AgentPeerChat](https://github.com/AgenticsWorks/AgentPeerChat) | (b) 무료 구간 | 그룹 32명 | 코어 미지원 | 39.5 | 조건부 | 파일 첨부 없음. 승인 버튼·네이티브 푸시 미확인, 에이전트별 브리지 프로세스. |
| [Stoat](https://stoat.chat/) | (b) 무료 구간 | 계정당 봇 5개 | 20MB (2차 자료) | 33.5 | 탈락 | 공식 호스팅 계정당 봇 5개. iOS 네이티브 앱 없음, 승인 버튼 없음. |
| [Google Chat](https://workspace.google.com/intl/en/products/chat/) | (c) 유료 전용 | 상한 미확인 | 개인 무료 봇 첨부 제한 | 26.5 | 탈락 | 봇끼리 대화 보장 없음, webhook 유료 전용, Pub/Sub 카드 등록, 방 쓰기 초당 1회 공유. |
| [Microsoft Teams](https://www.microsoft.com/en-us/microsoft-teams/free) | (c) 유료 전용 | 무료 개인용 사실상 0개 | 봇 그룹 첨부 기본 미지원 | 24.0 | 탈락 | 커스텀 봇은 업무용 테넌트 필요. 봇 메시지가 다른 봇에 전달되지 않음. |

## 리소스 사용량

- 한 프로세스 다중 토큰과 웹소켓·롱폴링 구조(Discord, Telegram, Mattermost, Zulip)가 가볍다.
- 에이전트별 프로세스 구조(AgentPeerChat, Delta Chat)는 메모리와 상시 연결이 중복된다.
- 자체 설치 사양은 Zulip RAM 2GB, Stoat 2 vCPU·RAM 2GB가 공식 기준이고, Mattermost·Prosody는 미확인이라 실측이 필요하다.
- 팬아웃 중복은 멘션 필터와 단일 브리지 중복 제거로 막는다.

## 남은 미확인

- Discord 통합 약 50개, Telegram 그룹 봇 20개는 2차 출처다.
- Zulip·Mattermost 봇 상한 공식 수치는 없다.
- Mattermost 무료 푸시는 시범 설치 뒤 실측이 필요하다.
- Lark 그룹 봇 15개와 API 월 쿼터는 미검증이다.
