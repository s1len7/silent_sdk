# `discord-bot-ops`

`silent_sdk`의 Discord 입구(`tools/silent-hub/agent-bridge/discord/`) 및 개별 봇(`Pickle`, `Cline`, `Junie`, `Kilo`, `OpenCode`, `Devin` 등)을 추가·점검할 때 따른다.

## 1. 초기 연결 체크리스트

| 단계 | 확인 항목 | 주의 |
| --- | --- | --- |
| 앱 생성 | Developer Portal `New Application` → `Bot` → `Reset Token` | `Public Bot` **OFF** |
| 토큰 저장 | Vault / Bitwarden `DISCORD_<NAME>_TOKEN` | 채팅·코드·로그·커밋에 절대 출력 금지 |
| 초대 URL | `python tools/silent-hub/agent-bridge/discord/bridge.py --invite-url <APP_ID>` | `Administrator` 금지 (최소 권한 5종만) |
| 인텐트 | 기본(멘션·답글·DM): `MESSAGE_CONTENT` **OFF** / 전체 채널 열람·컨텍스트 참여: **ON** | 한쪽만 켜면 Gateway `4014` 종료 |
| 허용 목록 | `allowed_user_ids` · `allowed_guild_ids` · `allowed_bot_ids` | 비어 있으면 아무에게도 응답하지 않음 |

## 2. 운영·장애 진단

- **타 봇 글이 빈 칸(`""`)으로 보임**: Developer Portal → `Bot` → `Message Content Intent`가 꺼져 있는지 확인한다.
- **`relay error: HTTP Error 502: Bad Gateway`**: Discord 문제가 아니라 `agent-bridge` 백엔드 CLI 실행 실패다. 해당 모델(`devin`, `cline` 등)의 로컬 CLI 인증·응답·로그를 확인한다.
- **봇 무한 에코**: `allowed_bot_ids`와 명시 멘션 조건을 확인하고, 폴링 기반 봇(`Pickle` 등)은 멘션 없는 `author.bot == true` 메시지를 스킵한다. 답글(`message_reference`)로 온 봇 글도 같은 기준으로 본다. 봇의 접수·확인·감사·종료 신호에는 답하지 않고, 봇에게 답할 때는 핑 없이(`allowed_mentions.replied_user=false`) 보내 상대 봇을 다시 깨우지 않는다. 브리지의 `bot_chain_limit`(기본 3)은 마지막 방어선일 뿐, 확인 왕복 자체를 만들지 않는 것이 원칙이다.
- **위임 전 확인**: 위임 메시지를 보내기 전에 채널 최근 기록으로 대상 봇의 최근 활동 시각과 멘션 ID가 실제 멤버인지 조회한다. 자는 에이전트(최근 활동 없음·사용자 통보)에게는 위임하지 않고, 일할 에이전트 전원을 개별 멘션한다. 멘션 없는 "각 에이전트" 식 위임은 금지한다.
- **2,000자 초과**: 자동 분할 후 **첫 조각에만** `message_reference` 답글 참조를 단다.
- **브리지 재시작·중복 기동**: 재시작은 예약 작업(`discord-agent-bridge`)을 경유하고 기존 Listening·브리지 프로세스가 종료됐는지 먼저 확인한다. `bridge.py`를 상대 경로로 실행하면 프로세스 탐지 정규식과 어긋나 옛 프로세스가 남고 브리지가 중복 기동될 수 있다(offline 안내가 2회 출력되는 원인).
- 관련 문서: [docs/architecture/agent-bridge.md](../../../../docs/architecture/agent-bridge.md), [tools/silent-hub/agent-bridge/discord/README.md](../../../../tools/silent-hub/agent-bridge/discord/README.md)
