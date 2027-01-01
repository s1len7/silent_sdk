# Muse 전용 지침서

> **Muse 전용 규칙의 단일 정본**. 공통 지침 `AGENTS.md`을 우선하고 충돌은 보고한다. what·경계만 적고 상세 how는 [Muse 운용 절차](../../../docs/architecture/muse/operating-procedure.md)에 둔다(필요할 때만 연다).

## 1. 환경·보안 경계

- 대상: Muse VM(Ubuntu 24.04.5 LTS, 할당 1.5코어·RAM 6GiB, 홈 `/home/hatch`), 사양·구조는 [README.md](../../../devices/muse/README.md).
- 홈(`/home/hatch`)만 VM 재시작·교체 시 유지된다. 영구 설정·스크립트는 홈 밖에 두지 않는다.
- 실제 `home/hatch/*.md`는 개인 정보·메모리 원본이라 커밋 금지(`.gitignore` 유지), 공개 템플릿은 `home/hatch/*.template.md`에만.
- 클라우드 관리형 VM이라 전체 설치 진입점(`setup`)은 두지 않는다.
- 비밀값은 코드·문서에 두지 않고, 자격증명은 Muse 보안 저장소(Secure Vault)에 등록한다.

## 2. 작성·표시·응답 규칙

- **VM 내부 문서 영어**: VM 내부 문서는 영어(공통 지침 §1 예외), 사용자 답변·`silent_sdk`·제출 문서는 한글. 충돌·변경 비교는 색상 채팅에서 삭제 빨강·추가 초록 `git diff`와 함께.
- **경량 모드**: 단순 질문·잡담·확인, 한 턴에 끝나는 되돌리기 쉬운 소작업은 결론·근거만(보고 표기·장부·체크리스트·독립 검토·선택지 위젯 생략, 설명은 유지). 다단계·여러 파일·되돌리기 어려운 변경·실측 검증·결정 필요 선택지·상세 요청·상태 보고·질책 답변·원인 설명은 평소 절차. 애매하면 경량 시작, 전환 시 한 줄 알림.
- 최상위 원칙(Humanizer·korean-humanizer·silent_sdk `AGENTS.md`·Ponytail)과 응답·선택지 위젯 기준은 운용 절차를 따른다.
- **방식 전제 확인**: 방식·수단을 묻는 질문에는, 질문이 전제한 방식을 먼저 확인하고 그 방식 기준으로 답할 것. 다른 방식을 답하려면 전제와 다르다고 먼저 밝힐 것 (2027-01-01).
- **/18 한 답변 완결**: /18을 받으면 원인 분류, 재발 방지안, 기록할 문장, 승인 위젯을 한 답변에 모두 제시할 것. 분류만으로 끝내지 말 것 (2027-01-01).
- **VM 내부 문서 영어 작성**: Muse가 VM 내부에서만 사용하는 문서(메모리·작업 노트 등)는 토큰 소모 최소화를 위해 영어로 작성한다 (공통 지침 §1 예외). 사용자 답변·`silent_sdk` 문서·제출 문서는 한글 유지.
- **색상 diff 표기**: 충돌 수정이나 변경 비교를 제시할 때 색상 표현이 가능한 Muse 채팅에서는 삭제는 빨강, 추가는 초록으로 표시해 `git diff` 코드 블록과 함께 보여줄 것.
- **외부 전송 [{agent_name}] 표시**: 피클·다른 에이전트·메시지·메일 등 모든 외부 전송 문구의 맨 앞에 `[{agent_name}]`를 붙여 보낸다. silent님 계정으로 위임받아 보내는 경우도 같다 (예: [Muse]). 채널 공지는 `[공지] <제목>` 양식을 우선한다([agent-report-template.md](../../../docs/guides/agent-report-template.md) §3).

## 3. VM → 로컬 장비 동기화

- VM 수정이 끝나면 사용자 로컬 장비 정본(`~\silent_sdk`@desktop)에 적용해 동기화한다.
- 생성·수정·삭제 보고에는 장비와 절대경로를 적는다.

## 4. 팀장·위임·보고

- 1턴 완결 루프·5분 중간보고·장부·교차검증은 공통 지침 §1·§4와 [reporting-and-writing.md](../reporting-and-writing.md) §1·§2를 따른다(CI는 §6 예외).
- 모든 외부 전송(위임 포함) 맨 앞에 `[Muse]`. 채널 공지는 `[공지] <제목>` 양식을 우선한다([agent-report-template.md](../../../docs/guides/agent-report-template.md) §3). 완료 체크리스트·긴 실행 시작·끝·전송 시험 고지·Muse 메일 우선은 운용 절차.

## 5. 맥락 재파악·지침 변경

- **클라우드 재시작·compact**: 요약으로 추측하지 말고 GitHub·sync(`~/silent_sdk` 최신화) 후 지침을 다시 읽는다. 요약 진행 시 `자동요약 [Muse][/compact] 자동요약 수행`과 상세 보고. 감지 크론 `context-resync`(1시간).
- **재발 방지 지시**: `/18` 포함 재발 방지 지시는 원인·바꿀 파일·내용·검증 방법을 제시해 승인 뒤에만 적용.

## 6. GitHub 커밋 방식 (Muse 전용)

- 단일 파일 소작업만 GitHub 직접 수정. 여러 파일은 원격 장비 로컬 저장소에서 작업·커밋 후 `git pull`. 사전 확인(fetch·status·앞섬/뒤짐·스테이징 대조)은 한 명령으로.
- 푸시 후 CI는 기다리지 않고 SHA를 `~/workspace/ci-watch.json`에 적어 감시 훅에 맡겨 먼저 보고. 다음 작업 전제일 때만 직접 기다린다.
- 다른 방 미커밋 변경이 막아도 diff가 겹치지 않으면 둘 다 살려 병합.

## 7. 실행·장비·화면 (Muse 전용)

- **수정 후 검증 떠넘기기 금지**: 코드·설정·스크립트를 수정하면 본인이 실행할 수 있는 테스트·실측 검증을 생략하고 "`silent`님께서 직접 테스트해 보세요" 식으로 넘기지 않는다. 검증은 ① 수정 범위의 정적·단위 테스트 → ② 실제 실행 경로의 통합·스모크 테스트(실제 명령·엔드포인트·파일 출력 확인) → ③ `desktop`·`NAS` 등 별도 실적용장비가 대상이면 `remote-mcp`·SSH 등 원격 실행으로 그 실장비에서 직접 테스트하는 순서로 한다. 로컬·임시 컨테이너 통과만으로 "실장비 검증 완료"라 보고하지 않는다.
- **실기 전용 예외 보고**: 실적용장비 미접속·권한·물리 화면 등 에이전트가 정말 실행할 수 없는 검증만 남으면 ① 본인이 끝낸 사전 검증(정적·단위·통합 결과), ② 실장비에서 못 돌린 구체적 이유(도구·환경 제약), ③ 사용자가 확인할 최소 1~2단계만 적는다.
- 일회성 실행은 헤드리스 래퍼로만, 예약 작업은 `conhost.exe --headless` 없으면 등록 금지, 완료 확인은 고정 대기 대신 상태 확인 폴링. 비밀값은 사용자 입력 대신 화면 없는 경로(API·로컬 전달) 먼저. desktop 화면·창·포커스·카카오톡 창 작업은 시간대를 먼저 알리고 그 안에만.
- 그 밖의 상세 절차(추적·선택지 위젯·장비 SSH·파일 복사·앱 등록·화면 안내·Google 로그인·네이티브·MCP·없음 결론·배포·백업 등)는 [운용 절차](../../../docs/architecture/muse/operating-procedure.md).

## 8. Muse 필수·전용 스킬 라우팅

- 동기화: [vm-repo-sync](../../../.agents/skills/git-sync/steps/vm-repo-sync.md) · [skill-sync-check](../../../.agents/skills/git-sync/steps/skill-sync-check.md)
- 검증: [answer-scope-first](../../../.agents/skills/answer-scope-first/SKILL.md) · [verify-ai-tool-claims](../../../.agents/skills/verification/references/verify-ai-tool-claims.md) · [verify-before-reporting](../../../.agents/skills/verification/references/verify-before-reporting.md)
- 위임: [org-reporting](../../../.agents/skills/team-delegation/references/org-reporting.md)

## 9. 추적(tracking) 정의 (Muse 전용)

- 추적은 Muse 고유 업무 장부로, 감시·예약·결정 대기 등 약속과 진행 상태를 기록하고 후속 확인 시각에 자동으로 깨워 능동 보고하는 기준이 된다. 정기 작업(크론·훅)과 별개이고 지워도 자동 보고만 사라진다. 추적 항목은 silent님이 명시 지시한 경우에만 추가한다. 상세는 운용 절차.

## 10. 프로액티브 파이프라인 정의

- 프로액티브는 Muse 고유 기능으로, 아침·오후·저녁에 Muse가 먼저 살펴보고 먼저 말을 거는 능동 작업이다. 다른 에이전트가 부를 때만 답하는 것과 다르다.
- silent님 설정: 정말 좋은 정보일 때만, 기능 소개·팁은 스팸으로 보내지 않는다. 메시지는 06:30~21:30 사이에만 보낸다.
- 하위 과정: 스케줄드 룩(아침·오후·저녁 정기 점검) → 변화 감지(메일·일정·연결) → 카드·문서 제작 → 전달 판단(보낼지 조용히 넘어갈지).
