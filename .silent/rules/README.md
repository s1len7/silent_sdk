# 에이전트 규칙 상세 절차

루트 `AGENTS.md`에는 무엇을 해야 하는지만 적고, 어떻게 해야 하는지는 이 폴더의 주제별 문서에 둡니다. 해당 업무를 수행할 때 필요한 파일만 엽니다.

루트 진입 문서는 [AGENTS.md](../../AGENTS.md)(절대 금지·승인 경계·핵심 라우팅), [SOUL.md](../../SOUL.md)(공통 성격), [IDENTITY.md](../../IDENTITY.md)(정체성 사실값), [USER.md](../../USER.md)(사용자 협업 선호), [TOOLS.md](../../TOOLS.md)(도구·장비 호출 규칙), [SECURITY.md](../../SECURITY.md)(보안 정책)입니다. 상황별 상세 라우팅은 [docs/agent/README.md](../../docs/agent/README.md)에 있습니다.

- [reporting-and-writing.md](reporting-and-writing.md) — 선택지 제시·선택 카드 순서, 업무 진행·보고(반복·배치 자동화 무중단 포함), 답변 범위·질문 유형, 차단 보고, 시험 전송 착수 보고, 역공학·지침서 관리, 글쓰기(Humanizer)·시각화 표현
- [team-member-guide.md](team-member-guide.md) — 전 CLI 팀원 공용 업무지침 (내부 코드 경계, 호출·스레드 맥락, 보고·중간산출물, 승인·Git/브랜치 격리, UTF-8·보안·`@everyone`·`@here` 금지, 세션·채팅방 관리)
- [git-and-repo.md](git-and-repo.md) — 파생 프로젝트 원칙, 설계 결정 승인 범위, 수정·커밋·푸시·CI·병합·정적 검사 베이스라인, 파일명·`.gitattributes`·`tmp/`, 공개 저장소·CalVer·비밀값, 라이선스·OSS, 이름 변경(`git mv`)·이동 보고, 명령어·스킬 이름 충돌 방지, 브랜치 규칙, 부록 다이어그램
- [legal-reference.md](legal-reference.md) — 국내 법령·판례·자치법규·행정규칙 참고 기준
- [coding-and-logging.md](coding-and-logging.md) — 가독성·오캄의 면도날, 호스트명 규칙, 주석 언어, Python·PowerShell·Bash·Docker 스타일, 개발환경·버전·호환성, 로그·`logfmt`·필수 로그 4지점, `tools/` 설정·폴더 구조 표준, `README.md` 최신성·디렉터리별 `README.md`, 도구 표시명·태스크명·실행 래퍼, 파라미터 설계, 경로 규칙(문서 상대링크·`SILENT_SDK_DIR`), 외부 응답의 원본 필드 보존
- [verification-and-security.md](verification-and-security.md) — 직접 확인·동일 조건 검증, 원인 특정 순서, 재발방지 대책, 좀비 프로세스 방지, 비밀값 로드 표준·단일 폴러 원칙, 규칙 기록 판단·상주 프로세스 수명, 찌꺼기 전수 대조
- [device-and-setup.md](device-and-setup.md) — 장비 작업 방식·비방해·VM 경계·폴링 pause, AI 모델 선택·채팅 첨부 파일, 위임·모니터링, `silent_sdk` 구조·스킬·애드온, 전체 셋업 공통 동작, `README` 형식, 상시 운영 신뢰성 기준(백오프·타임아웃·로그 상한), 장비·에이전트 추가 체크리스트, 사용량 초과 회복 시점 기록
- [agents/](agents/README.md) — 에이전트별 전용 지침 단일 정본(`muse.md`·`pickle.md`). `.silent/agents/`는 서브에이전트 정의용이며 섞지 않는다
- [tailscale.md](tailscale.md) — Tailscale 전용: Joined 등 표시 상태 전제, 사용자 자격과 기기 등록 구분
