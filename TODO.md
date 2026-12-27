# TODO

silent_sdk 개선 작업 목록입니다. 끝나면 항목을 지웁니다.

## SKIP 판정

- [x] 리눅스·macOS bash 모듈 의미 점검: 파일 존재만이 아니라 PATH, 실행 권한, 서비스 등록, 그룹 소속까지 확인하는지 모듈별로 본다. (82개 `setup[-_]*.sh` 전수 정적 점검 완료, `setup_codyssey_proxy.sh` `launchctl list` 확인 보강)

## 로그

- [x] 로그 포맷 통일: 모듈 출력 첫 줄 형식(환경 정보, 분기 결과, 완료·SKIP·FAIL 사유), 전체 셋업 요약 표 형식(모듈명, 결과, 소요시간, 사유), 파일 로그 logfmt를 맞춘다. 공용 로깅 함수에 형식 함수를 넣고 모듈이 손봐질 때마다 옮기는 방식.

## 리팩토링

- [x] 문서 리팩토링1: 루트 및 각 장비별 README.md와 AGENTS.md의 역할을 구체화한다. 기존 README.md에 적힌 내용중 AGENTS.md에 적는것이 더 적합할 경우, 그 내용을 이동시킨다. 그 반대의 경우도 마찬가지다.
- [x] 문서 리팩토링2: .agents/rules/*.md 와 docs/architecture/*.md의 역할이 겹치는 면이 있다. docs/와 .agents/ 부터 각 하위구조별 역할 재정의와 재배분해야한다. 배분 후 변경된 링크 반영도 필수다.
- [x] 문서 리팩토링3: AGENTS.md 최상단에 정의(definition) 섹션 추가 (2026-12-27 `## 정의` 섹션으로 통합 정리)
- [x] 문서 리팩토링4: TODO.md 문서 최신화. 일부 완료된것들이 비완료로 표시되고 있음 (2026-12-27 코드·문서 대조 반영)
- [x] 문서 리팩토링5: SKILLS 중 지침·규칙 성격 문장을 규칙 파일로 분리 (2026-12-27 `git-commit-push` → `.agents/rules/git-and-repo.md` 반영 완료)

### 수정방향
```markdown
- AGENTS.md: 본문에는 항상 적용되는 `판단 기준`·`금지`·`승인` 경계와, `어느 문서를 언제 열어야 하는지`를 적는다. 문서 연결시 "상세 절차" 링크 대신 "커밋·푸시 업무 전에 git-and-repo.md를 열 것"처럼 조건과 행동을 같이 적는다.
- .agents/rules/*.md: 영역이 정해진 뒤의 `상세` 기준·형식·예외입니다.
- .agents/skills/*/SKILL.md: 특정 업무의 시작부터 검증까지 `순서`입니다.
```

## 추가기능

- [x] 로컬 CLI 에이전트에 Context7, Github MCP 설치 기능 추가하기 (setup-context7-mcp.ps1, setup-github-mcp.ps1)
- [x] Muse, Pickle 아키텍처 다이어그램 문서화 (`docs/architecture/interface-map.md`, `system-topology.md`, `pickle.md`, `devices/muse/README.md`)
- [x] desktop Aside 셋업기능 추가 (setup-aside.ps1, Project 등록 포함)

- [x] desktop 안드로이드 마이크 테스트 https://github.com/teamclouday/AndroidMic (Galaxy A25 연결·PC 수신 확인, CABLE Output 레벨 재확인 남음)

- [x] desktop Omniroute 테스트 (Vaaya provider 응답 확인)
- [x] desktop Omniroute 셋업기능 추가 (setup-omniroute.ps1, 전체 셋업 마지막 단계 활성화)

- [x] desktop openultron 테스트 (OmniRoute 두뇌 연결, Ears ready 확인. 실제 발화 시험 남음)
- [x] desktop openultron 셋업기능 추가 (setup-openultron.ps1)

- [ ] desktop vercel 테스트
- [ ] desktop supabase 테스트
- [ ] desktop figma 테스트
- [ ] desktop lovable 테스트

- [x] 에이전트간 정보 공유 방법 설계 (`docs/architecture/agent-profiles.md` 커넥터 매트릭스, `shared-context.md`, `org-chart.md` — 일부 `미확인` 칸 보강 남음)
  - 예. 각 에이전트들이 가진 커넥터들 비교 -> 공통 커넥터 발견 -> 커넥터로 소통창구로 사용

- [x] tools/open-agent-relay 이름 변경: tools/agent-bridge (2026-12-27 폴더·문서·CI·참조 41파일 일괄 전환 완료)
- [ ] `tools/control-chat-ui` Muse 사이드채팅방 목록 조회·전환(`list_rooms` / `select_room`) 추가 — 비포커스 `InvokePattern` 기준, 타 에이전트 위임 후보 (2026-12-26)

- [x] 각 에이전트별 명령어 한눈에 파악할 자료 만들기 (`docs/guides/agent-commands-cheatsheet.md`)
- [x] Mi Pad 4에 Tailscale 설치·로그인 (2026-12-27 Google Play 원격 설치, tailnet 이름 `mi-pad-4` 접속 확인)

- [ ] Cline 이슈 분석 및 디버깅 (응답 없음·사고 반복, 디버깅 끝나기 전에는 작업 맡기지 않음) (2026-12-27)
- [ ] Grok build 사용량 초과 인지기능 추가

- [x] Ollama NAS->Desktop으로 기능이전 검토 (compose 이전 완료, 실 데이터 이전·기동 확인 대기)
- [x] Openwebui NAS->Desktop으로 기능이전 검토 (compose 이전 완료, 실 데이터 이전·기동 확인 대기)
