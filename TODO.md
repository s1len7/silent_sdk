# Project Todos

silent_sdk 개선 작업 목록입니다. 
<!-- Active 항목이 끝나면 [x]로 바꾸고 Completed 맨 밑으로 옮깁니다. -->

## Ongoing(상시)
<!-- 상시 항목은 완료체크하지 않는다. 상시이기때문 -->
- [ ] `AGENTS.md` refactoring
- [ ] `.agents/rules/` refactoring
- [ ] `.agents/skills/` refactoring
- [ ] silent-tray 리브랜딩 (폴더·참조, `silent-manager` 등)

## Active
- [ ] 리네이밍 잔여 정리: agent-bridge가 silent-tray 밑으로 이동한 뒤 남은 이름·경로·예약 작업 리네이밍을 silent-tray 방에서 이어서 처리 (2026-12-30 agent-bridge 방에서 이관)

- [ ] GitHub Pages(`docs/index.html`)에 `StatiCrypt` AES-256 암호화 적용 (`PAGES_ENCRYPT` true/false 원복 스위치 + `PAGES_PASSWORD` Secret + `.github/workflows/pages.yml` + `Settings → Pages → GitHub Actions`) (2026-12-28)
- [ ] GLaDOS 컨셉 적용 (2026-12-28 계획)
  - ① 무료 성능 확보: Piper 시험 파이프라인으로 페르소나 말투·길이 검증, 테마 `eye`
  - ② 유료 연동 테스트 최소: ElevenLabs 라이브러리 무료 미리듣기, 한국어 짧은 문장 1회(약 25크레딧)
  - ③ 둘 다 성공 시 실사용 적용: ElevenLabs 파이프라인을 위성에 지정, 기본 파이프라인은 무료 유지, 월 예산 8,000크레딧, 잔량 2,000 이하 무료 폴백 자동화
  - 단계: 0 오버레이 확인(낮) → 1 테마 eye+모듈 보장 키 → 2 페르소나 에이전트(도구 assist+assist_alarms, 텍스트 10건 검증) → 3 무료 시험 파이프라인 → 4 목소리 선정 → 5 실사용 파이프라인 → 6 예산·폴백 → 7 효과음·장치 이름(엔티티 영향 확인 후) → 8 호출어 glados 전환(12-31 측정 분석 후)
  - 페르소나: 한국어 존댓말, 정중하지만 은근히 비꼬는 투, 최대 두 문장 60자, 실용 명령 실행 우선
  - 결정 항목: 테마 eye 추천, 말투 초안 수준, 목소리 라이브러리 우선, 예산 8,000/폴백 2,000
- [ ] 음성 채팅 허브 오픈소스 프로젝트 구상 (2026-12-28)
  - 브라우저에서 접근 가능하고, Home Assistant·OpenUltron 등과 서로 소통 가능해야 한다
    - 단, 아예 새로만들어서 OpenUltron을 대체하는것도 가능함(작업양과 시간에 따라 판단해야함)
      - 생각해본 이름은 open-agent-smith
        Open-source Personal Electronic Network 
        Artificial General Electronic Nexus Terminal 
        Smart Management Intelligence Throughout Hardware
  - HA Assist 채팅처럼 세션이 끝나면 사라지지 않고 대화 기록이 누적 관리돼야 한다
  - 한 페이지에서 제어 가능한 서비스들의 채팅 기록이 누적돼 보여야 한다
  - OpenUltron HUD·GLaSSIST처럼 음성 UI(듣는 중·생각 중·말하는 중)가 표현돼야 한다
  - 음성 입력이 기본이고, 텍스트 입력은 플랜 B로 지원한다
  - 페이지 UI는 폰, 태블릿, TV, PC를 지원해야한다
- [ ] desktop vercel 테스트
- [ ] desktop figma 테스트
- [ ] desktop lovable 테스트
- [ ] GLaSSIST·HA 음성 설정 백업: setup-glassist 보장값을 실제 값(임계값 0.75/0.75, 대화 타임아웃 30초, 침묵 종료 1.5초, 노이즈 게이트 10dB)으로 맞추고, sherpa-test 파이프라인·에이전트 프롬프트 구성을 저장소 문서에 기록
- [ ] silent-tray 기능추가 - 매크로 입력기능 - 사용자가 지정한 값을 봇이 자동으로 입력수행하는 기능

- wakeword 엔진 테스트
  - [ ] openwakeword
  - [ ] microWakeWord

- [ ] control-chat-ui 신규기능추가: 음성인식 기능 바로켜기 (뮤즈부터 구현)
  - [ ] 1. 뮤즈 음성인식 기능 바로 켜기 
  - [ ] 2. 피클 음성인식 기능 바로 켜기

- [ ] control-chat-ui에 wake word engine 심기 -> wake word 감지시 음성인식기능 바로켜기


- [ ] TODO: 장비 계층화 리팩토링 - devices/<device_name> 구조를 devices/generic-window/<device_name>, devices/generic-ubuntu/<device_name>, devices/mac-os/<device_name> 으로 os별 계층화한다.

- [ ] TODO: 워크스페이스 리브랜딩 - silent_sdk > silent-adk



- [ ] tools/* 각각 디렉토리 구조 리팩토링 하기(현재는 *.log, *.json, *.py, *.txt등 너무 여러 성격의 파일들이 섞여있음)
- 예: tools/*/test   # test 관련파일
- 예: tools/*/config # 설정파일
  ...


## Completed
 
- [x] 리눅스·macOS bash 모듈 의미 점검: 파일 존재만이 아니라 PATH, 실행 권한, 서비스 등록, 그룹 소속까지 확인하는지 모듈별로 본다. (82개 `setup[-_]*.sh` 전수 정적 점검 완료, `setup_codyssey_proxy.sh` `launchctl list` 확인 보강)
- [x] 로그 포맷 통일: 모듈 출력 첫 줄 형식(환경 정보, 분기 결과, 완료·SKIP·FAIL 사유), 전체 셋업 요약 표 형식(모듈명, 결과, 소요시간, 사유), 파일 로그 logfmt를 맞춘다. 공용 로깅 함수에 형식 함수를 넣고 모듈이 손봐질 때마다 옮기는 방식.
- [x] 문서 리팩토링1: 루트 및 각 장비별 README.md와 AGENTS.md의 역할을 구체화한다. 기존 README.md에 적힌 내용중 AGENTS.md에 적는것이 더 적합할 경우, 그 내용을 이동시킨다. 그 반대의 경우도 마찬가지다.
- [x] 문서 리팩토링2: .agents/rules/*.md 와 docs/architecture/*.md의 역할이 겹치는 면이 있다. docs/와 .agents/ 부터 각 하위구조별 역할 재정의와 재배분해야한다. 배분 후 변경된 링크 반영도 필수다.
- [x] 문서 리팩토링3: AGENTS.md 최상단에 정의(definition) 섹션 추가 (2026-12-27 `## 정의` 섹션으로 통합 정리)
- [x] 문서 리팩토링4: TODO.md 문서 최신화. 일부 완료된것들이 비완료로 표시되고 있음 (2026-12-27 코드·문서 대조 반영)
- [x] 문서 리팩토링5: SKILLS 중 지침·규칙 성격 문장을 규칙 파일로 분리 (2026-12-27 `git-commit-push` → `.agents/rules/git-and-repo.md` 반영 완료)
- [x] 로컬 CLI 에이전트에 Context7, Github MCP 설치 기능 추가하기 (setup-context7-mcp.ps1, setup-github-mcp.ps1)
- [x] Muse, Pickle 아키텍처 다이어그램 문서화 (`docs/architecture/interface-map.md`, `system-topology.md`, `pickle.md`, `devices/muse/README.md`)
- [x] desktop Aside 셋업기능 추가 (setup-aside.ps1, Project 등록 포함)
- [x] desktop 안드로이드 마이크 테스트 https://github.com/teamclouday/AndroidMic (Galaxy A25 연결·PC 수신 확인, CABLE Output 레벨 재확인 남음)
- [x] desktop Omniroute 테스트 (Vaaya provider 응답 확인)
- [x] desktop Omniroute 셋업기능 추가 (setup-omniroute.ps1, 전체 셋업 마지막 단계 활성화)
- [x] desktop openultron 테스트 (OmniRoute 두뇌 연결, Ears ready 확인. 실제 발화 시험 남음)
- [x] desktop openultron 셋업기능 추가 (setup-openultron.ps1)
- [x] 에이전트간 정보 공유 방법 설계 (`docs/architecture/agent-profiles.md` 커넥터 매트릭스, `shared-context.md`, `org-chart.md` — 일부 `미확인` 칸 보강 남음)
  - 예. 각 에이전트들이 가진 커넥터들 비교 -> 공통 커넥터 발견 -> 커넥터로 소통창구로 사용
- [x] tools/open-agent-relay 이름 변경: tools/silent-tray/agent-bridge (2026-12-27 폴더·문서·CI·참조 41파일 일괄 전환 완료)
- [x] 각 에이전트별 명령어 한눈에 파악할 자료 만들기 (`docs/guides/agent-commands-cheatsheet.md`)
- [x] Mi Pad 4에 Tailscale 설치·로그인 (2026-12-27 Google Play 원격 설치, tailnet 이름 `mi-pad-4` 접속 확인)
- [x] Ollama NAS->Desktop으로 기능이전 검토 (compose 이전 완료, 실 데이터 이전·기동 확인 대기)
- [x] Openwebui NAS->Desktop으로 기능이전 검토 (compose 이전 완료, 실 데이터 이전·기동 확인 대기)
- [x] Windows-Skydive 싱글턴 미구현 업스트림 이슈 등록: desktop GitHub CLI 셋업 완료 후 gh CLI로 등록 (v0.2.3, 단일 인스턴스 플러그인·뮤텍스 없음, 창 닫기는 트레이 숨김이라 재실행마다 인스턴스 생성, 서버는 포트 8766 충돌로 차단) (2026-12-28, https://github.com/DollarAkshay/Windows-Skydive/issues/1)
- [x] [Azure AI Translator](https://portal.azure.com/auth/login/)
- [x] desktop supabase 테스트
- [x] [kalil0321/reverse-api-engineer](https://github.com/kalil0321/reverse-api-engineer) 테스트하기 (2026-12-29 VM 격리 실측: 0.20.0 설치·dry-run 통과, 텔레메트리 없음, 자격증명은 모델에 가려지나 HAR·생성 클라이언트 .env에 평문 저장)
- [x] reverse-api-engineer desktop 셋업 모듈 추가: 설정 템플릿·실행 스크립트만 `tools/reverse-api-engineer/`에 두고 데이터(`RAE_HOME`)는 저장소 밖 기본 위치 사용, `hide_credentials` 유지, 무료 OpenCode 경로 dry-run까지 desktop 실기 검증 (2026-12-29)
- [x] `tools/silent-tray/control-chat-ui` Muse 사이드채팅방 목록 조회·전환(`list_rooms` / `select_room`) 추가 — 비포커스 `InvokePattern` 기준, 타 에이전트 위임 후보 (2026-12-26) (2026-12-29 완료)
- [x] Cline 이슈 분석 및 디버깅 (응답 없음·사고 반복, 디버깅 끝나기 전에는 작업 맡기지 않음) (2026-12-27) (2026-12-29 완료)
- [x] discord junie 디버깅 - 도구제공 안됨 개선방안 + 지시 잘림 디버깅 (2026-12-29 완료)
  - link: ("현재 세션에는 Discord 메시지 전송이나 멘션된 에이전트에 위임하는 도구가 없어 조사를 시작하지 못했습니다. 인용된 원 지시도 중간에 잘려 조사 조건과 보고 표를 확인할 수 없습니다.")[https://discord.com/channels/1585707946778689628/1585707947529474080/1587079483075072041]
- [x] Grok build 사용량 초과 인지기능 추가 (2026-12-29 완료)
- [x] 서브디렉토리별 용량체크 오픈소스 탐색 (2026-12-29 완료)
- [x] silent-tray 기능추가 - 싱글톤으로 유튜브 자동재생, 일시정지기능 추가 (PhoneBox쪽에 레거시 코드 존재) (2026-12-29)
- [x] discord aside 디버깅 - "[aside] offline (model=aside)"
- [x] supabase ER다이어그램 문서화
- [x] sherpa-onnx Home Assistant 연동 테스트 (2026-12-28)
  - 공식 Wyoming STT 서버(wyoming-faster-whisper)의 sherpa 백엔드(`--stt-library sherpa`)로 한국어 모델 시험: 스트리밍 zipformer-korean-2024-06-16 / 오프라인 zipformer-korean-2024-06-24 / SenseVoice 한국어
  - faster-whisper와 병행해 지연·정확도 수치 비교, 이기면 파이프라인 STT 교체 검토. GLaSSIST는 HA 경유라 손댈 것 없음
- [x] agent-bridge 추가기능검토 (2026-12-29 완료: OpenAI 호환 엔드포인트·Ollama 연결 확인, `openai_http` `tools`·`tool_calls`·`image_url` 패스스루 `f8ffacb`, 동적 `model_id_prefix`·`model_label` 네이밍 `f9b713e`, `desktop` 실측 `/v1/models` 15종·`junie` 응답 성공)
- [x] discord kilo 디버깅 - 보고내용 잘림현상 원인파악 및 디버깅 (2026-12-29 완료: `9c2eab6`·`fdc5ccf` 교차검증 후 `bridge.py` `referenced_message` 상한을 `prompt_context_chars`로 통일하고 기본값 `2000→6000` 상향·테스트)
- [x] VS Code Remote Tunnels 폰 접속 테스트 — desktop 터널 `silent-desktop` 연결됨(2026-12-29), 폰 vscode.dev 접속 확인됨(새로고침 후), 같은 폴더 확인됨, 터미널 확인, 서비스 설치 여부 결정 (2026-12-29) (완료 2026-12-29)
- [x] silent-tray 리팩토링 (완료 2026-12-29)
  - AS-IS: 윈도우 트레이 UI + 웹서버에서 상태표시 구조
  - 진행(2026-12-29): 1단계 완료 — `core.py`/`cli.py` 분리(`6f775cc`), `tui.py`·한글 단축키·통합 스크린세이버(`da9ba3a`~`ba9ee49`), `cli.py pair`·원격 업데이트(`1e8a768`)
- [x] 삼성노트북 신규기능추가 - zed 셋업 후 셋팅하기
  - [x] 모든 폴더 신뢰 기본값 추가
  - [x] 기본셋팅 설정페이지 스킵하기
  - [x] ~/silent_sdk 기본폴더 열어놓기
  - [x] 터미널 패널 열어놓기
- [x] agent-bridge 디버깅: openai 엔드포인트로 연결시 모델리스트 안뜨는 문제 분석
- [x] 자동화 기능 추가 - 수신 이메일중 `수신거부` 혹은 `Unscribe` 기능이 있으면 수신거부 자동처리 해줄것. 이때 어떤 목적의 메일은 수신거부 할 수 있는지 선택 가능하면 **모두** 수신거부할것.
- [x] tools/silent-tray/control-chat-ui 신규기능: pickle 사용량 한도 도달 인지기능추가
- [x] tools/silent-tray/agent-bridge 신규기능: pickle 사용량한도 도달 인지기능 추가
- [x] silent-tray 기능변경: 스크린세이버 - orb 색상을 배경과 같은 톤의 그린 스타일로 맞추기
- [x] TODO: git mv로 tools/youtube ->  tools/silent-tray/youtube 로 이동 + 깨진링크 맞추기
- [x] TODO: git mv로 tools/control-chat-ui ->  tools/silent-tray/control-chat-ui 로 이동 + 깨진링크 맞추기
- [x] TODO: git mv로 tools/pickle-remote-bridge ->  tools/silent-tray/pickle-remote-bridge 로 이동 + 깨진링크 맞추기
- [x] TODO: git mv로 tools/channel-purge ->  tools/channel-ops/channel-purge 로 이동 + 깨진링크 맞추기
- [x] `Win + Z` 같이 자주쓰는 단축키 치트시트 페이지 만들기 (2026-12-30 `docs/guides/shortcuts-cheatsheet.md`)
