# Discord 에이전트 단체채팅 계획과 구현 기록

2026-12-25 00:22 KST 지시로 시작한 밤샘 과제다. 코드 구현까지 풀자동으로 하고,
실기기 테스트는 silent님이 컴퓨터를 제어할 수 있을 때 함께 한다.
선정 근거는 `.agents/architecture/agent-group-chat-benchmark.md`(Discord 1순위)다.
사용법과 설정 순서는 [README.md](README.md)를 본다.

## 확인한 현재 상태 (2026-12-25 00:23 KST, desktop SSH 읽기 전용)

- desktop에 Discord 앱 미설치, 설치 모듈 없음. imac에만 설치 스크립트 있음.
- 기존 포트: `tools/silent-tray/agent-bridge/slack/`(에이전트별 래퍼),
  `tools/silent-tray/agent-bridge/agentpeerchat/`(한 프로세스, 프로필별 스레드, 표준 라이브러리만).
  Discord는 agentpeerchat 방식을 따른다.
- 프로필 16개: relay, cline, junie, kilo, hermes, freebuff, devin, duckapi, antigravity,
  gemini, claude, opencode, codex, kiro, grok, pickle.
  pickle은 로컬 백엔드가 없어 프로필 슬롯만 두고, 토큰이 생긴 뒤에 켠다.
- 작업 당시 desktop 미커밋은 silent-tray 묶음과 `devices/desktop/README.md` 1줄이었다.
  이후 다른 방 작업(헤드리스 훅 강화 등)으로 미커밋이 늘었으며, 그 파일들은 건드리지 않는다.
  트레이 등록은 그 묶음이 커밋된 뒤로 미룬다.

## 기본값 결정 (풀자동이라 묻지 않고 정함, 함께 테스트할 때 조정 가능)

1. 응답 방식 기본값은 멘션·답글·DM만. 채널 전체 응답은 설정 옵션으로 두고,
   그때만 `MESSAGE_CONTENT` 특권 인텐트를 요청한다. 멘션·DM은 인텐트 없이도 본문이 온다.
2. 허용 목록(`allowed_user_ids`, `allowed_guild_ids`, `allowed_bot_ids`)이 비어 있으면
   아무에게도 응답하지 않는다. 에이전트가 셸까지 닿으므로 기본값은 닫힌 쪽이다.
   거부한 발신자 ID는 로그에 남겨 설정을 쉽게 한다.
3. 봇끼리는 명시 멘션이 있고 `allowed_bot_ids`에 있을 때만 응답해 에코 루프를 막는다.
   자기 메시지는 무시한다.
4. 긴 답장은 2,000자 단위로 나누고, 첨부 파일 답장 경로(`[[attach: 파일명]]`,
   `attachment_root` 안 파일만)를 둔다.
5. 커밋·푸시하지 않는다. Discord 앱 실제 설치, 계정·봇 생성, 토큰 입력,
   예약 작업 등록·활성화도 하지 않는다. 코드와 모듈만 구현하고 모의 테스트로 검증한다.
6. 헤드리스 규칙을 따른다. `-WindowStyle Hidden` 단독 사용 금지,
   백그라운드는 `conhost.exe --headless`, Python이 PowerShell·cmd를 자식으로
   띄울 때는 `CREATE_NO_WINDOW` 필수. 이 브리지는 Python에서 자식 콘솔을 띄우지 않는다.

## 구현한 것 (2026-12-25 밤샘 과제)

### 1. 공통화

- `tools/silent-tray/agent-bridge/bridge-client/relay_client.py` 신규: 로그 형식, 프롬프트 파싱,
  Relay 호출, 긴 텍스트 나누기, 토큰 환경변수 읽기. agentpeerchat과 discord가 같이 쓴다.
- `tools/silent-tray/agent-bridge/agentpeerchat/bridge.py`가 공통 모듈을 쓰게 고쳤다.
  기존 공개 이름과 동작(답장 성공 뒤 ACK, 반복 실패 상한)은 그대로다.
- `tools/silent-tray/agent-bridge/bridge-client/README.md`에 공통 모듈을 등록했다.

### 2. Discord 브리지 `tools/silent-tray/agent-bridge/discord/`

- `bridge.py`: 표준 라이브러리만으로 Gateway 웹소켓(핸드셰이크·프레임·하트비트·
  재연결·resume)과 REST 전송. 한 프로세스, 토큰 있는 프로필 전부 스레드로.
  토큰 없는 프로필은 건너뜀. 멘션 판정, 허용 목록, 봇 에코 방지, 타이핑 표시,
  답글 참조, `429` 재시도(`retry_after`), 첨부 정보 전달, 중복 메시지 제거.
  `--check-config`, `--invite-url <application_id>` 보조 명령 포함.
  초대 권한은 최소 권한(채널 보기, 메시지 보내기, 스레드 메시지, 파일 첨부,
  메시지 기록 보기)만 요청하고 `Administrator`는 넣지 않는다.
- `config.example.json`: agentpeerchat과 같은 프로필 16개 모양,
  토큰 환경변수 `DISCORD_<NAME>_TOKEN`, 허용 목록은 빈 값(닫힌 기본값).
- `run.ps1` / `run.bat`: `Get-SilentSecret.ps1`로 토큰 로드,
  Relay 토큰 폴백은 agentpeerchat과 동일. `-CheckConfig`로 설정만 검증 가능.
- `setup-discord-bridge.ps1`: 예약 작업 `discord-agent-bridge` 등록 스크립트.
  `conhost.exe --headless`로 실행하고, 등록만 하며 시작하지 않는다.
  `-CheckOnly` 상태 확인, `-Remove` 제거 포함.
- `README.md`: 구조, 실행법, Developer Portal 순서, 토큰 저장, 초대, 허용 목록,
  함께 테스트 체크리스트, 미검증 항목.
- `tests/test_bridge.py`, `tests/README.md`: 모의 Gateway·REST로 멘션 필터,
  허용 목록, 에코 방지, 나누기, `429`, 첨부, 프레임 코덱, resume·치명적 종료 코드 테스트.

### 3. Discord 앱 설치 모듈 (desktop)

- `devices/desktop/scripts/setup-discord.ps1` 신규: 공식 배포 경로에서 받아
  코드 서명 확인 후 조용히 설치, 이미 있으면 SKIP, 자동 실행 항목 정리,
  `-CheckOnly`로 설치 없이 상태만 확인 가능.
- `devices/desktop/setup.ps1`에 `discord` 단계 등록,
  `devices/desktop/README.md`에 Discord 항목 추가(기존 미커밋 변경 보존).
- `tools/silent-tray/agent-bridge/README.md`에 채팅방 포트 표와 discord 포트 추가.

## 검증한 것 (실기기 없이)

1. discord 29개·agentpeerchat 4개 단위 테스트 통과. relay는 73개 중 71개 통과,
   2개 실패는 기존 `Junie`/`junie` 대소문자 기대값 차이로 이번 변경과 무관하다.
2. 새·변경 PowerShell 파일 파싱 검사와 UTF-8 BOM 확인, 헤드리스 훅 검사 통과.
3. desktop에서 `setup-discord.ps1 -CheckOnly` 실행해 미설치 보고 확인(설치하지 않음).
4. `bridge.py --check-config`로 예시 설정 검증.
5. `git status`와 diff로 다른 방 미커밋 묶음을 건드리지 않았는지 확인.
6. 독립 검토 1회, 지적 수정 후 재확인. 예약 작업 실행 시간 제한, 파일 로그,
   첨부 거부 확대, URL 스킴 검증, 봇 연쇄 상한, 채널 허용 목록 등을 반영했다.

## 미검증 (함께 테스트할 때 확인)

1. Discord 앱 설치 모듈 실제 실행(공식 설치 파일의 `--silent` 동작, 서명 주체 표기,
   설치 뒤 자동 실행 항목)과 재실행 SKIP.
2. 실제 봇 토큰으로 Gateway Identify·READY, 멘션·DM·답글 왕복.
   답글 멘션 핑이 없을 때 본문이 비어 오는지 여부.
3. 긴 답장 나누기, 파일 첨부 수신·송신, 봇끼리 멘션의 실제 동작.
4. 예약 작업 등록·시작과 로그온 자동 실행, 트레이 등록.
5. 채널 전체 응답 옵션과 `MESSAGE_CONTENT` 인텐트 조합.

## 함께 테스트할 때 순서

1. Discord 앱 설치 모듈 실제 실행과 SKIP 재실행 확인.
2. 서버 1개, 봇 1개(hermes부터) 만들어 토큰을 Vaultwarden `DISCORD_HERMES_TOKEN`에 저장.
3. 초대 URL로 봇 초대, `config.json`에 허용 사용자·서버 ID 입력.
4. 브리지 단일 프로필 실행, 멘션 왕복, 긴 답장, 파일 첨부, 봇끼리 멘션 확인.
5. 나머지 프로필은 토큰만 넣으면 켜지는지 확인하고, 예약 작업과 트레이 등록.
