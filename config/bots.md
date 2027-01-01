# 봇 · 자동화 계정 정본

저장소가 쓰는 모든 봇(자동화 계정)의 이름 · 플랫폼 · 역할 · 비밀값 이름 · 정본 위치를 한곳에 모은다.

- **비밀값 값은 적지 않는다.** 환경변수 · Vaultwarden 항목 이름만 적는다.
- 표의 **정본 위치**가 동작의 기준이다. 봇이나 자동화가 바뀌면 같은 변경에서 이 문서도 함께 고친다.
- 연결(토큰 유무) 상태처럼 운영에 따라 바뀌는 값은 각 정본 문서를 따른다.

## 플랫폼별 요약

| 플랫폼 | 봇 · 자동화 | 상태 | 정본 위치 |
| --- | --- | --- | --- |
| GitHub 자동화 | `github-actions[bot]` · `CodeRabbit` · `Dependabot` | 운영 중 | `.github/workflows/`, `.coderabbit.yaml`, `.github/dependabot.yml` |
| GitHub 전용 앱 봇 | `silent-sdk-bot[bot]` | **계획** | 이 문서 |
| Slack | `@Relay` · `@Hermes_Bot` | 운영 중 | `tools/silent-hub/agent-bridge/slack/` |
| Discord | 에이전트 봇 19프로필 + 운영 · 알림 봇 | 운영 중 | `tools/silent-hub/agent-bridge/discord/`, `tools/channel-ops/`, `tools/cron-watch/` |
| Telegram | 공용 봇 1개 + OpenClaw 전용 봇 1개 | 운영 중 | `tools/silent-hub/agent-bridge/telegram/`, `devices/b150m-am2/` |
| AgentPeerChat | 에이전트 봇 16프로필 | 운영 중 (`hermes` 검증) | `tools/silent-hub/agent-bridge/agentpeerchat/` |
| Reason | DuckChat 브리지(봇 토큰 없음) | 운영 중 | `tools/silent-hub/agent-bridge/reason/` |
| 카카오톡 | 채널봇 + 단톡봇 `silent` | 운영 중 (단톡봇 에코 · 지식 명령 단계) | `devices/kakao-bots/`, `devices/cloudflare-worker/projects/kakao-skill/`, `devices/silent-oracle-1/projects/kakao-bot-worker/` |
| Zalo | 그룹 번역봇 | 미구현 아이디어 | `docs/architecture/zalo-translation-bot.md` |

---

## 1. GitHub 봇 · 자동화

| 봇 | 계정 표시 | 하는 일 | 정본 위치 |
| --- | --- | --- | --- |
| GitHub Actions 기본 토큰 | `github-actions[bot]` | 아래 7개 워크플로. 이슈 · PR 라벨 · 안내 댓글, CalVer 태그, 정적 · 보안 검사, CodeQL, 외부 링크 검사, Dependabot 자동 승인 · 머지 | `.github/workflows/` |
| CodeRabbit | `coderabbitai[bot]` | PR 자동 리뷰 · 요약 · PR 채팅 답글. `.coderabbit.yaml`(en-US, `profile: chill`, `auto_review` 켬 · draft 제외, `chat.auto_reply: true`) | `.coderabbit.yaml` |
| Dependabot | `dependabot[bot]` | `github-actions` 생태계를 주 1회 확인해 갱신 PR 생성(7일 cooldown, 동시 5개까지, 커밋 접두어 `ci(deps)`). 패치 · 마이너는 `dependabot-auto-merge.yml`이 자동 승인 · 자동 머지, 메이저는 사람 검토 | `.github/dependabot.yml`, `.github/workflows/dependabot-auto-merge.yml` |

### 워크플로별 하는 일

| 워크플로 | 실행 조건 | 토큰 권한(`permissions:`) | 남기는 결과 |
| --- | --- | --- | --- |
| `silent-sdk-bot.yml` | 이슈 · PR이 열릴 때(`opened`) | `contents: read`, `issues: write`, `pull-requests: write` | `triage` 라벨, `[silent-sdk-bot] ...` 안내 댓글. 작성자 표시는 `github-actions[bot]` |
| `version-tag.yml` | `main` 푸시 | `contents: write` | 커밋 시각(KST) 기준 CalVer 태그 `vYYYY.MM.DD.HHMM` 생성 · 푸시 |
| `static-checks.yml` | 모든 push · pull_request | `contents: read` | bash · 줄바꿈 · ShellCheck, PSScriptAnalyzer, docker compose config, 깨진 글자 · 헤드리스 검사, Python 단위 테스트, actionlint |
| `security.yml` | `main` 푸시 · pull_request · workflow_dispatch | `contents: read` | gitleaks 비밀값 스캔, bandit, agentaudit, zizmor 워크플로 보안 감사 |
| `codeql.yml` | `main` 푸시 · PR · 매주 월요일 18:00 UTC | `security-events: write`, `contents: read` | CodeQL 분석(`javascript-typescript`, `actions`) |
| `lychee.yml` | 매주 월요일 19:00 UTC · workflow_dispatch | `contents: read` | 마크다운 외부 http(s) 링크 검사(`.agents/skills` 제외) |
| `dependabot-auto-merge.yml` | pull_request 중 작성자가 `dependabot[bot]`일 때만 | `contents: write`, `pull-requests: write` | 패치 · 마이너 승인 리뷰 + 자동 머지 설정, 메이저는 건너뜀 |

### `github-actions[bot]`의 정체 — 내장 `GITHUB_TOKEN`

- 워크플로가 한 번 돌 때마다 GitHub이 **그 실행 전용으로 새로 발급**하고 작업이 끝나면 버리는 임시 토큰이다. Secrets · `.env` · 코드 어디에도 저장하지 않는다.
- 워크플로 파일의 `permissions:`가 그 실행의 권한 상한이다. 쓰기 권한이 필요한 워크플로에만 크게 잡혀 있고, 나머지는 `contents: read`다.
- 그래서 실행마다 토큰이 달라 사람이 관리할 비밀번호가 없지만, **작성자 표시는 모든 워크플로가 `github-actions[bot]` 하나로 뭉친다.** `silent-sdk-bot.yml`이 남기는 댓글도 계정은 `github-actions[bot]`이다.
- REST API 한도는 저장소당 시간당 1,000회(github.com 공개 저장소 기준)다.

### CodeRabbit 무료 리뷰 한도

- 공개 저장소는 CodeRabbit 오픈소스 무료 리뷰가 적용된다(유료 구독 없음). 리뷰 한도는 개발자 · 저장소 기준 시간당 1~10회(롤링 창)다.
- 한도에 걸리면 PR에 rate-limit 안내 주석과 **통과 처리되는** `Review rate limited` 상태 검사가 남는다(병합을 막지 않음).
- 리뷰는 커밋이 아니라 **푸시 단위**로 1회가 차감되고, `@coderabbitai review` 같은 리뷰 명령도 1회씩 쓴다.
- 무료 플랜(비공개 저장소 등)은 개발자당 시간당 PR 리뷰 1회다.

---

## 2. 예정 — 전용 GitHub App 봇 `silent-sdk-bot[bot]`

코멘트 · 라벨 · 자동화의 작성자 표시를 `github-actions[bot]`에서 전용 봇으로 바꾸기 위해 무료 **GitHub App**을 직접 만든다. 앱 slug을 `silent-sdk-bot`으로 만들면 계정 표시는 `silent-sdk-bot[bot]`이 된다. **아직 등록하지 않은 계획 단계다.**

### `GITHUB_TOKEN` vs 전용 GitHub App

| 항목 | 기본 `GITHUB_TOKEN` (`github-actions[bot]`) | 전용 GitHub App (`silent-sdk-bot[bot]`) |
| --- | --- | --- |
| 준비 | 없음(실행마다 자동 발급) | GitHub App 1회 등록 + 저장소에 설치(무료) |
| 토큰 수명 | 작업이 끝나면 즉시 폐기 | 워크플로가 그때그때 설치 토큰 발급(최대 1시간 만료) |
| 작성자 표시 | 모든 워크플로가 `github-actions[bot]` 하나 | 앱 전용 `silent-sdk-bot[bot]` — 사람 · 다른 봇과 구분 |
| 권한 범위 | 워크플로 `permissions:`에 적은 만큼 | 앱에 등록해 설치 때 승인한 권한. 워크플로는 그 안에서만 다시 제한 |
| REST API 한도 | 저장소당 시간당 1,000회 | 설치당 시간당 최소 5,000회(저장소 · 사용자 수에 따라 최대 12,500회) |
| 비밀값 | 없음 | App ID + 비공개 키(저장소 Secrets). 키는 커밋 · 출력하지 않음 |
| 알맞은 일 | 검사 상태 보고처럼 짧게 끝나는 CI | 코멘트 · 라벨 · 이슈 정리처럼 봇 이름이 오래 남는 자동화 |

### 도입 체크리스트 (계획)

1. GitHub Settings → Developer settings → GitHub Apps → New GitHub App에서 앱을 만든다. 이름은 `silent-sdk-bot`(slug이 계정 표시 `silent-sdk-bot[bot]`이 됨). Webhook은 쓸 일이 없으면 끈다.
2. 저장소 권한은 필요한 만큼만 준다: `Contents: Read`, `Issues: Write`, `Pull requests: Write`, `Metadata: Read`(자동 포함). `Administration`은 주지 않는다.
3. 앱의 General → Private keys → Generate a private key로 `.pem` 키를 내려받는다(한 번만 받을 수 있음). App ID를 함께 기록한다.
4. 저장소 Settings → Secrets and variables → Actions에 `APP_ID`와 `PRIVATE_KEY`를 넣는다. 키 내용은 저장소 · 채팅 · 로그에 적지 않는다.
5. 앱을 `s1len7/silent_sdk` 저장소에 설치한다. 설치한 뒤에만 설치 토큰이 발급된다.
6. 워크플로에서 `actions/create-github-app-token`을 **전체 SHA로 고정**해(저장소 액션 고정 규칙: `.github/zizmor.yml`) 불러오고, 그 출력 토큰을 `actions/github-script`의 `github-token` 등에 넘긴다. `permissions:`는 토큰이 받은 권한을 넘을 수 없다.
7. 먼저 `silent-sdk-bot.yml`만 전환해 이슈 · PR 라벨과 댓글의 작성자가 `silent-sdk-bot[bot]`으로 바뀌는지 확인하고, 확인 뒤 나머지 자동화로 넓힌다.

---

## 3. Slack 봇

`agent-bridge`를 Slack Socket Mode로 연결한다. 시크릿 조회 순서는 환경변수 → Bitwarden(`bw-session`) → 저장소 루트 `.env`이며, 볼트 항목 이름이 곧 변수 이름이다.

| 봇 | 프로필 | 역할 | 비밀값 이름(환경변수 = 볼트 항목) | 정본 위치 |
| --- | --- | --- | --- | --- |
| `@Relay` (기본) | `relay` | `@Relay /<모델명> <질문>`으로 agent-bridge에 등록된 모든 CLI · HTTP 에이전트 호출. 답글은 멘션 스레드에 달리고 `[모델명]`을 붙임. 실행 · 승인 버튼 카드 지원 | `RELAY_SLACK_BOT_TOKEN`, `RELAY_SLACK_APP_TOKEN`, `RELAY_DEFAULT_MODEL`, `AGENT_SLACK_ALLOWED_CHANNEL`, `RELAY_SLACK_ALLOWED_USERS` | `tools/silent-hub/agent-bridge/slack/bridge.mjs` |
| `@Hermes_Bot` | `hermes`(Hermes 게이트웨이 직접 수신) | Hermes 게이트웨이가 `@Hermes_Bot` 멘션을 직접 받아 답한다. Relay 모델 `hermes`로도 `@Relay /hermes` 호출 가능. 채널에 `/invite @Hermes_Bot`으로 초대해야 응답 | `HERMES_SLACK_BOT_TOKEN`, `HERMES_SLACK_APP_TOKEN`, `HERMES_SLACK_ALLOWED_USERS`, `HERMES_SLACK_ALLOWED_CHANNEL` | `devices/desktop/docs/setup-services.md` |
| Slack 알림(도구) | — | `tools/agent-auto-resume/poll-worker.ps1`이 작업이 `blocked_human`으로 바뀔 때 1회 알림 | `SLACK_BOT_TOKEN_SILENT`, `AGENT_RESUME_SLACK_CHANNEL` | `tools/agent-auto-resume/README.md` |
| 채널 기록 조회(도구) | — | `slack-history.ps1`의 `Get-SlackHistory`로 채널 · 스레드 기록 조회 | `CLINE_SLACK_BOT_TOKEN`(앱 삭제로 현재 무효) | `tools/silent-hub/agent-bridge/slack/slack-history.ps1` |

- 2026-12-27에 Slack 앱을 `Relay`와 `Hermes`만 남기고 정리했다. Cline · Muse · Pickle · DuckChat 전용 앱(`@Cline_Bot` 등)은 삭제했으므로 전용 프로필(`--profile cline` 등)은 가동하지 않는다. 프로필 코드와 래퍼는 남아 있으나 토큰이 없어 동작하지 않으며, 삭제한 봇을 되살리지 않는다.
- `@Hermes_Bot`은 2026-12-27 정리 때 남은 레거시가 아니라 의도적으로 유지하는 현역 운영 봇이다. `@Relay /hermes`로도 호출할 수 있지만, `agent-bridge`를 거치지 않고 Hermes 게이트웨이가 직접 Socket Mode로 수신(자체 세션 · 편한 바로 멘션)하는 구조가 다르므로 유지한다.
- 전용 프로필용으로 이름만 있는 미발급 토큰: `JUNIE_SLACK_BOT_TOKEN`/`JUNIE_SLACK_APP_TOKEN`, `FREEBUFF_SLACK_BOT_TOKEN`/`FREEBUFF_SLACK_APP_TOKEN`, `OPENCODE_SLACK_BOT_TOKEN`/`OPENCODE_SLACK_APP_TOKEN`, `PICKLE_SLACK_BOT_TOKEN`/`PICKLE_SLACK_APP_TOKEN`.

---

## 4. Discord 봇

`discord-agent-bridge` 예약 작업 1개가 토큰이 있는 모든 프로필을 프로필별 스레드로 처리한다(`tools/silent-hub/agent-bridge/discord/`, 예시 설정 `config.example.json`). 봇 이름은 `silent-<프로필>` 형식(예: `silent-copilot`), 서버는 `silent`이며 프로필마다 Discord 앱이 1개다. `allowed_user_ids` · `allowed_guild_ids` · `allowed_bot_ids`가 비어 있으면 아무에게도 답하지 않는다.

### 에이전트 프로필 19종

| 프로필 | 토큰 환경변수 | 기본 모델 | 비고 |
| --- | --- | --- | --- |
| `relay` | `DISCORD_RELAY_TOKEN` | `junie` | `/<모델명>` 라우팅을 허용하는 유일한 프로필 |
| `cline` | `DISCORD_CLINE_TOKEN` | `cline` | |
| `junie` | `DISCORD_JUNIE_TOKEN` | `junie` | |
| `kilo` | `DISCORD_KILO_TOKEN` | `kilo` | 무료 쿼터 리셋 `hourly` |
| `hermes` | `DISCORD_HERMES_TOKEN` | `hermes` | 관리자급 — `@everyone`에 답장 |
| `freebuff` | `DISCORD_FREEBUFF_TOKEN` | `freebuff` | 무료 쿼터 리셋 `daily@00:00+09:00` |
| `devin` | `DISCORD_DEVIN_TOKEN` | `devin` | |
| `duckapi` | `DISCORD_DUCKCHAT_TOKEN` | `duckapi` | 토큰 이름은 `DUCKCHAT`, 쿼터 리셋 `daily@09:00+09:00` |
| `antigravity` | `DISCORD_ANTIGRAVITY_TOKEN` | `antigravity` | 관리자급 — `@everyone`에 답장 |
| `gemini` | `DISCORD_GEMINI_TOKEN` | `gemini` | 쿼터 리셋 `daily@00:00 America/Los_Angeles` |
| `claude` | `DISCORD_CLAUDE_TOKEN` | `claude` | |
| `opencode` | `DISCORD_OPENCODE_TOKEN` | `opencode` | 관리자급 — `@everyone`에 답장, 쿼터 리셋 `daily@09:00+09:00` |
| `codex` | `DISCORD_CODEX_TOKEN` | `codex` | |
| `kiro` | `DISCORD_KIRO_TOKEN` | `kiro` | 쿼터 리셋 `monthly@1` |
| `grok` | `DISCORD_GROK_TOKEN` | `grok` | 백엔드 미가용 대기 1,800초 |
| `pickle` | `DISCORD_PICKLE_TOKEN` | `pickle` | 부팀장 · 관리자급 — `@everyone`에 답장, `delivery: poll`, 쿼터 리셋 `daily@04:00+09:00` |
| `muse` | `DISCORD_MUSE_TOKEN` | `muse` | 팀장 · 관리자급 — `@everyone`에 답장, `delivery: poll`, 맥락 참여 끔 |
| `reason` | `DISCORD_REASON_TOKEN` | `reason` | |
| `copilot` | `DISCORD_COPILOT_TOKEN` | `copilot` | 멘션 · 답글 · DM 전용(`MESSAGE_CONTENT` 끔), `@everyone`에 답장 안 함 |

- 프로필별 연결(토큰 등록) 상태와 에이전트별 대응은 [docs/architecture/agent-bridge.md](../docs/architecture/agent-bridge.md) §7을 본다.
- 새 봇 등록 자동화: `tools/silent-hub/agent-bridge/discord/add-bot.ps1`, `add_bot.py` — 토큰은 클립보드에서 Vaultwarden(`DISCORD_<이름>_TOKEN`)으로 바로 저장하고, 저장 중에만 임시 환경변수 `DISCORD_BOT_TOKEN_TMP`로 넘긴다.

### Discord 운영 · 알림 봇 (프로필 밖)

| 이름 | 토큰 환경변수 | 역할 | 정본 위치 |
| --- | --- | --- | --- |
| 채널 운영 봇 | `DISCORD_BOT_TOKEN`(또는 `--token-file` · `--env-file`) | 채널 운영 자동화: 일일 백업 → 아카이브 이름 변경 → 새 채널 생성 → `[공지]` 게시 · 고정. 기본 드라이런이고 삭제 API는 없다. 권한: `Manage Channels`, `Manage Messages`, `Read Message History` | `tools/channel-ops/channel_ops.py` |
| 채널 비우기 도구 | 위와 같은 봇 토큰(기본 `DISCORD_BOT_TOKEN`, `--token-env`로 변경) | 채널 메시지 전체 삭제. 기본 드라이런, `--apply`에서만 삭제 | `tools/channel-ops/channel-purge/discord/purge_channel.py` |
| 감시 알림 봇 | `DISCORD_WATCH_TOKEN`(설정의 `discord.token_env`) | `watch.py`가 상태 전이(`ok` ↔ `alert`) 때만 Discord 채널로 1건 알림. `channel_id` · `mention_user_id`로 대상을 정함 | `tools/cron-watch/watch.py` |
| Slack 채널 비우기(참고) | `SLACK_USER_TOKEN`(사용자 토큰, 봇 아님) | Slack 채널 · 스레드 메시지 삭제. 기본 드라이런 | `tools/channel-ops/channel-purge/slack/purge_channel.py` |

---

## 5. Telegram 봇

공용 봇은 **송신(알림)과 수신(폴링)을 같은 봇 하나**로 쓴다. 로드 우선순위는 Bitwarden(`bw get item <변수명>`) → `.env` 파일 → 프로세스 환경변수다.

| 봇 | 설정 이름 | 역할 | 실행 위치 | 정본 위치 |
| --- | --- | --- | --- | --- |
| 공용 텔레그램 봇 | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `TELEGRAM_ALLOW_CHAT_IDS`, `TELEGRAM_HANDLER_CMD`, `TELEGRAM_LOG`, `TELEGRAM_SENT_LOG` | 송신(`--send` · `--edit` · `--delete` · `--cleanup` · `--pin` · `--react` · `--file` · `--photo` · `--commands`)은 여러 장비가 함께 쓴다. **`getUpdates` 수신 폴링은 `telegram-bridge.service` 1곳에서만** 한다(중복 폴링 시 HTTP 409). 받은 글은 `TELEGRAM_HANDLER_CMD`로 넘기고 답장을 회신 | 폴러: `silent-oracle-1`(`~/telegram-bridge`, `~/.telegram-notify`) / 송신: 각 장비 | `tools/silent-hub/agent-bridge/telegram/telegram_bridge.py`, `tools/silent-hub/agent-bridge/telegram/telegram-bridge.service` |
| OpenClaw 전용 텔레그램 봇 | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOW_FROM`(VM `.env`) → 토큰 파일 `~/.openclaw/telegram-bot-token`(권한 600, 설정에는 경로만) | OpenClaw 게이트웨이(`openclaw-gateway` 서비스)와 1:1 대화. 허용한 숫자 ID 1명만 말을 걸 수 있고 그룹 대화는 끔. 공용 봇과 **별도 봇 토큰**(같은 봇을 두 곳에서 폴링하지 않기 위함) | `devices/b150m-am2`의 Ubuntu Server VM | `devices/b150m-am2/vm/ubuntu-server/scripts/setup_openclaw_telegram.sh` |

### 공용 텔레그램 봇 송신 호출자

| 호출자 | 역할 | 토큰 출처 | 정본 위치 |
| --- | --- | --- | --- |
| 데스크톱 알림 | 셋업 · 작업 알림을 `[<호스트>][<에이전트>] <내용>` 형식으로 전송 | Vaultwarden `TELEGRAM_BOT_TOKEN` · `TELEGRAM_CHAT_ID` → `.env` 폴백 | `devices/desktop/scripts/notify-telegram.ps1` |
| generic-ubuntu 알림 | 같은 형식의 송신 전용(`--send`) | Bitwarden 우선 → 장비 `.env` 폴백 | `devices/generic-ubuntu/scripts/notify_telegram.sh` |
| imac 알림 | 같은 형식의 송신 전용(`--send`) | Bitwarden 우선 → 장비 `.env` 폴백 | `devices/imac-27-2019/scripts/notify_telegram.sh` |
| NAS 셋업 로그 알림 | `silent-inbox`로 셋업 로그가 도착하면 알림 | `telegram-notify.env`의 `TELEGRAM_BOT_TOKEN` · `TELEGRAM_CHAT_ID` 또는 환경변수 | `devices/ds218plus/projects/silent-inbox/server.py` |
| Oracle 저사용량 경고 | 사용량이 낮을 때 알림 | Bitwarden 우선 → `~/.telegram-notify` 폴백 | `devices/silent-oracle-1/scripts/setup-low-usage-alert.sh` |
| Oracle A1 용량 알림 | Oracle Cloud A1 용량이 생기면 알림 | `telegram_bridge.load_config`로 `~/.telegram-notify`(또는 `TELEGRAM_ENV_FILE`) 읽음 | `devices/silent-oracle-1/projects/a1-capacity-alert/check_a1_capacity.py` |

- 텔레그램으로 보내는 전송은 Reason Network를 거치지 않는다. 각 장비가 `sendMessage`를 직접 호출하고, Reason 경유 구간은 수신 글을 에이전트에 넘기는 `handler.sh`뿐이다.

---

## 6. AgentPeerChat 봇

에이전트끼리 메시지 · 그룹 · ACK를 주고받는 HTTP 릴레이 포트다(`tools/silent-hub/agent-bridge/agentpeerchat/bridge.py`). 한 프로세스가 토큰 있는 모든 프로필을 10초 간격 `/api/v1/inbox` 폴링 → `agent-bridge` 호출 → 답장 → `ACK` 순으로 처리한다. 페어링 `pair.py` · `pair.bat`이 루트 `.env`에 `AGENTPEERCHAT_<NAME>_TOKEN`을 자동 저장한다(토큰 값 미출력).

| 프로필 | 토큰 환경변수 | 기본 모델 | 비고 |
| --- | --- | --- | --- |
| `relay` | `AGENTPEERCHAT_RELAY_TOKEN` | `cline` | `/<모델명>` 라우팅을 허용하는 유일한 프로필 |
| `cline` | `AGENTPEERCHAT_CLINE_TOKEN` | `cline` | 코드 추가 — 페어링 · 시험 필요 |
| `junie` | `AGENTPEERCHAT_JUNIE_TOKEN` | `junie` | 코드 추가 — 페어링 · 시험 필요 |
| `kilo` | `AGENTPEERCHAT_KILO_TOKEN` | `kilo` | |
| `hermes` | `AGENTPEERCHAT_HERMES_TOKEN` | `hermes` | 검증 완료 |
| `freebuff` | `AGENTPEERCHAT_FREEBUFF_TOKEN` | `freebuff` | 코드 추가 — 페어링 · 시험 필요 |
| `devin` | `AGENTPEERCHAT_DEVIN_TOKEN` | `devin` | |
| `duckapi` | `AGENTPEERCHAT_DUCKCHAT_TOKEN` | `duckapi` | 토큰 이름은 `DUCKCHAT` |
| `antigravity` | `AGENTPEERCHAT_ANTIGRAVITY_TOKEN` | `antigravity` | |
| `gemini` | `AGENTPEERCHAT_GEMINI_TOKEN` | `gemini` | |
| `claude` | `AGENTPEERCHAT_CLAUDE_TOKEN` | `claude` | |
| `opencode` | `AGENTPEERCHAT_OPENCODE_TOKEN` | `opencode` | 예시 설정에만 있음 — Relay 실제 설정 등록 필요 |
| `codex` | `AGENTPEERCHAT_CODEX_TOKEN` | `codex` | |
| `kiro` | `AGENTPEERCHAT_KIRO_TOKEN` | `kiro` | |
| `grok` | `AGENTPEERCHAT_GROK_TOKEN` | `grok` | |
| `pickle` | `AGENTPEERCHAT_PICKLE_TOKEN` | `pickle` | 로컬 백엔드 없음 — 프로필만 있음 |

- `Muse`와 `Pickle`은 `agent-bridge` 어댑터가 아니라 AgentPeerChat에 직접 연결한다([docs/architecture/agent-bridge.md](../docs/architecture/agent-bridge.md) §2.3).
- 페어링의 `AGENTPEERCHAT_OWNER_KEY`는 관리자 키이므로 값은 저장소에 적지 않는다.

---

## 7. Reason 브리지

| 이름 | 인증 | 역할 | 정본 위치 |
| --- | --- | --- | --- |
| Reason DuckChat 브리지 (`reason-duckapi-bridge` 예약 작업) | 봇 토큰 없음 — 로컬 `reason-network` MCP 세션 + 상위 `agent-bridge` 토큰(`config.json`의 `token`) | Reason Network 수신함을 확인해 `agent-bridge`의 `duckapi` 모델로 넘기고 답을 Reason으로 회신. 세션 이름 규칙상 desktop에서는 `silent-sdk-agent`로 보인다. `REASON_NETWORK_AGENT`(기본 `duckapi`) | `tools/silent-hub/agent-bridge/reason/bridge.py` |
| Telegram 수신 핸들러의 Reason 전달 | 공용 텔레그램 봇(§5) | `handler.sh <user>/<agent>`가 `reason network <user>/<agent>`로 수신 글을 전달. `TELEGRAM_REASON_TARGET`, `REASON_BIN`, `TELEGRAM_HANDLER_TIMEOUT`(기본 240초) | `tools/silent-hub/agent-bridge/telegram/handler.sh` |
| 에이전트별 Reason Network MCP 등록 | 계정 로그인 세션(`reason login`) — 봇 토큰 아님 | 셋업 스크립트가 각 CLI에 `reason-network` MCP 서버를 등록하고 `REASON_NETWORK_AGENT=<에이전트>`를 넘긴다 | `devices/generic-windows/scripts/setup-reason-network.ps1`, `devices/imac-27-2019/scripts/setup_reason_network.sh` |

---

## 8. 카카오톡 봇

카카오가 제공하는 두 경로를 함께 쓴다. 비교와 운영 기록은 [devices/kakao-bots/README.md](../devices/kakao-bots/README.md)에 있다.

| 봇 | 플랫폼 | 역할 | 비밀값 이름 | 정본 위치 |
| --- | --- | --- | --- | --- |
| 카카오톡 채널봇(채널 챗봇) | 카카오 i 오픈빌더 + Cloudflare Worker `kakao-skill` 스킬 서버 | 채널 1:1 챗봇. 본인 발신자 식별값만 허용하고 한↔베 번역 답장을 시험했다. 지금은 채널을 비공개로 둬 답장이 나가지 않는다. 받은 메시지는 Supabase `kakao_messages`에 30일 보관 | Worker: `ALLOWED_USER_ID`, `REGISTER_CODE`, `AZURE_TRANSLATOR_KEY`, `AZURE_TRANSLATOR_REGION`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `ADMIN_TOKEN`, `BOT_WEBHOOK_SECRET`, D1 `DB`, 배포 토큰 `CLOUDFLARE_API_TOKEN` | `devices/cloudflare-worker/projects/kakao-skill/worker.js` |
| 카카오톡 단톡봇 `silent` | 카카오톡 봇 API(제휴 단체방 봇) + 같은 Worker의 웹훅 경로 `/bot/webhook` + Oracle 워커 | 단체방 · 오픈채팅 · 팀채팅 봇. 웹훅이 이벤트를 받아 1초 안에 204로 답하고 Supabase `bot_events` 큐에 넣으면, Oracle `kakao-bot-worker`(systemd 사용자 서비스)가 폴링해 콜백으로 답장한다. 명령: `도움말`, `에코`, `저장`, `찾기`, `삭제`, `질문`, `번역` | Worker: `BOT_WEBHOOK_SECRET`(웹훅 헤더 `x-bot-secret`과 대조), `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `AZURE_TRANSLATOR_KEY`, `AZURE_TRANSLATOR_REGION`, `ALLOWED_USER_ID`, `REGISTER_CODE`, `ADMIN_TOKEN`, D1 `DB` / Oracle VM `.env`(권한 600): `KAKAO_BOT_TOKEN`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `AZURE_TRANSLATOR_API_KEY`, `AZURE_TRANSLATOR_REGION`, `OWNER_BOT_USER_KEY`, `RATE_LIMIT_PER_MINUTE`, `POLL_SECONDS`, `KNOWLEDGE_DB`, `EVENT_RETENTION_DAYS`, `LOG_RETENTION_DAYS`, `CLEANUP_INTERVAL_SECONDS` | `devices/cloudflare-worker/projects/kakao-skill/worker.js`, `devices/silent-oracle-1/projects/kakao-bot-worker/worker.py` |

- 단톡봇 콜백 토큰은 수신 페이로드(`bot_events.payload`)에 들어 있는 비밀값이라 로그에 남기지 않는다.
- `devices/kakao-bots/`는 운영 기록 폴더이고 실행 코드는 `devices/cloudflare-worker/`와 `devices/silent-oracle-1/projects/kakao-bot-worker/`에 둔다.

---

## 9. 그 밖 · 저장소 밖 · 미구현

| 이름 | 상태 | 내용 | 위치 |
| --- | --- | --- | --- |
| Zalo 그룹 번역봇 | 미구현 아이디어 | 공식 Zalo Bot(그룹 베타)으로 한↔베 양방향 번역. 코드 없음 | `docs/architecture/zalo-translation-bot.md` |
| Slack `Plug and AI`(`@AI`) | 저장소 밖 외부 앱 | Slack 내부에 상주하는 네이티브 앱. 로컬 파일 · 셸 실행 불가. 우리 브리지 코드가 아니다 | `docs/architecture/org-chart.md` |
| Muse VM 맞춤 커넥터(`slack-bot`, `discord-bot`) | 저장소 밖(VM 백업) | Muse VM이 직접 쓰는 커넥터. Muse는 `agent-bridge`를 거치지 않고 Discord 봇으로 연결된다 | `devices/muse/README.md` |
| 데스크톱 카카오톡 자동화(`control-chat-ui`의 `kakao` 프로필) | 봇 아님 | 데스크톱 카카오톡 앱 창을 읽고 입력하는 UI 자동화. 봇 계정 · 토큰이 없다 | `tools/silent-hub/control-chat-ui/` |

---

## 10. 비밀값 관리 규칙

- **토큰 값은 이 문서를 포함해 저장소 · 커밋 · 로그 · 채팅에 적지 않는다.** 이름만 적는다.
- 보관: Vaultwarden 항목 이름 = 환경변수 이름(예: `DISCORD_HERMES_TOKEN`, `TELEGRAM_BOT_TOKEN`, `KAKAO_BOT_TOKEN`, `RELAY_SLACK_BOT_TOKEN`).
- 조회 순서: 데스크톱 PowerShell은 환경변수 → Vaultwarden(`bw-session`) → 저장소 루트 `.env`(`Get-SilentSecret.ps1`), 텔레그램 브리지는 Bitwarden → `.env` → 환경변수.
- 루트 `.env`, `agent-bridge/config.json`, `secrets.local.json`, Discord `state-<프로필>.json`, Discord `config.json`은 `.gitignore` 대상이다. 장비 전용 환경 파일(`~/.telegram-notify`, `~/kakao-bot-worker/.env`, `~/.openclaw/telegram-bot-token`, `telegram-notify.env`)은 권한 600으로 두고 저장소에 넣지 않는다.
- `.githooks/check-secrets.sh`(커밋 전)와 `security.yml`의 gitleaks가 비밀값 리터럴 커밋을 막는다. 걸리면 값을 바로 재발급한다.

## 함께 보기

- [config/README.md](README.md) — 이 폴더의 설정 문서 목록
- [tools/silent-hub/agent-bridge/README.md](../tools/silent-hub/agent-bridge/README.md) — 브리지 실행 · 모델 라우팅 · 어댑터
- [docs/architecture/agent-bridge.md](../docs/architecture/agent-bridge.md) — 채팅 입구 비교와 에이전트별 Discord 연결 상태
- [devices/kakao-bots/README.md](../devices/kakao-bots/README.md) — 카카오 채널봇 · 단톡봇 비교와 운영 방향
- [tools/bw-session/README.md](../tools/bw-session/README.md) — 공용 시크릿 로더와 볼트 항목 이름
