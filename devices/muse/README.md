# Muse VM

2026-12-26 기준. Muse VM의 사양과 파일 구조다.

## 사양

| 항목 | 값 |
|---|---|
| CPU | Intel Xeon Platinum 8321HC @ 1.40GHz, 4코어로 보임 |
| CPU 할당 한도 | 1.5코어 공유 |
| 메모리 | 7.8GiB로 보임, 할당 한도 6GiB |
| GPU | 없음 |
| 디스크 | 홈 150GB, 루트 오버레이 7.5GB |
| OS | Ubuntu 24.04.5 LTS, 커널 7.0.0 |
| hostname | htch-runtime |
<!-- | 계정 | root (관리자) | -->
| 홈 | `/home/hatch` |
| Python | 3.12.3 |

- CPU와 메모리는 VM 안에서 보이는 값보다 실제 할당 한도가 작다. 다른 작업과 나눠 쓰는 구조다.
- 홈 디렉토리는 VM 재시작·교체에도 유지된다. 홈 밖(`/usr/local`, `/etc` 등)은 사라질 수 있다.

## 기능

- `Muse` 에이전트가 동작하는 클라우드 관리형 VM (전체 설치 진입점 없음, [Muse 전용 지침](../../docs/agent/rules/agents/muse.md))
- 홈 `/home/hatch`은 VM 재시작·교체에도 유지돼 지침·메모리·맞춤 커넥터·스킬·목표 폴더를 보존하고, 시스템 영역(`/opt/muse`, `/opt/hatch`)은 배포마다 교체되는 읽기 전용
- Tailscale로 desktop·NAS에 SSH 접속, 브라우저·음성 받아쓰기·음성 메모 사용 (제약은 [constraints.md](../../docs/architecture/muse/constraints.md))

<details>
<summary>## 전체구조</summary>

Muse가 VM에서 보는 전체 구조다. 읽기 전용 영역도 포함한다.


<details>
<summary>1. 홈 루트 — Muse가 관리</summary>

```text
/home/hatch/                  Muse VM 홈 (root 계정)
├── AGENTS.md                 silent_sdk 지침 동기화본
├── SOUL.md                   페르소나
├── IDENTITY.md               이름·정체성
├── USER.md                   사용자 정보
├── TOOLS.md                  도구 메모
├── HEARTBEAT.md              하트비트 설정
├── PROACTIVE_PREFERENCES.md  능동 메시지 선호
├── MEMORY.md                 장기 메모리 정본
├── memory/                   메모리 상세
│   ├── 2026-12-10.md         날짜별 기록 (12-10 ~ 12-26)
│   ├── topics/               주제별 상세 (silent-sdk, home-infra 등)
│   ├── people/               사람 기록
│   ├── groups/               그룹 기록
│   ├── products/             상품 기록
│   ├── shopping/             쇼핑 기록
│   └── log/                 로그
├── silent_sdk/               저장소 검토용 복사본 (정본은 desktop)
├── docs/                     Muse 제품 문서 (기능·정책·장비 가이드)
├── config/                   설정 (skills.yaml 선호, home.yaml 등)
├── hooks/                    훅 정의·스크립트·상태
├── dreams/                   정렬 합성 등 배경 작업 산출물
├── agents/                   런타임 에이전트 영역
├── channels/                 채널 영역
├── data/                     데이터
├── assets/                   자산
├── subscriptions/            구독
├── user/                     사용자 파일
└── workspace/                작업 공간 (폴더 225개)
    ├── custom-connectors/    맞춤 커넥터 6개
    │   └── custom.<이름>/
    │       ├── CONNECTOR.md  커넥터 운용 문서
    │       ├── connector.yaml 설명자
    │       └── bin/          도우미 스크립트
    ├── custom-skills/        맞춤 스킬 34개
    │   └── <이름>/
    │       ├── SKILL.md      스킬 절차
    │       └── skill.yaml    설명자
    ├── goals/                목표별 작업 폴더 92개
    │   └── <목표>/
    │       ├── GOAL.md       목표 노트
    │       ├── files/        사용자에게 보이는 문서
    │       └── hidden_files/ 내부 기록
    ├── your_files/           사용자에게 전달하는 파일
    └── (프로젝트별 산출물 폴더 다수)
```

</details>

<details>
<summary>2. 시스템 스킬 — 읽기 전용, 배포마다 교체</summary>

```text
/opt/muse/
├── skills/                   시스템 스킬 59개
│   ├── custom-connector-setup/   맞춤 커넥터 제작 절차
│   │   ├── SKILL.md
│   │   ├── bin/              도우미 (자격증명 주입 등)
│   │   ├── references/       참고 문서
│   │   └── templates/        커넥터 문서 템플릿
│   ├── documents/            문서 작성
│   ├── email-management/     이메일
│   ├── flight-booking/       항공 예약
│   ├── shopping/             쇼핑
│   └── (그 외 54개)
└── assets/                   시스템 자산
```

</details>

<details>
<summary>3. 시스템 커넥터 — 읽기 전용, 배포마다 교체</summary>

```text
/opt/hatch/
├── connectors/               시스템 커넥터 368개
│   └── <커넥터>/
│       ├── CONNECTOR.md      운용 문서
│       ├── connector.yaml    설명자
│       ├── manifest.yaml     매니페스트
│       └── references/       참고 문서
├── bin/                      커넥터 CLI 실행 파일 다수
├── skills/                   커넥터 부속 스킬
├── workflow-skills/          워크플로 스킬
├── assets/                   자산 (artifacts, hooks, ideas)
└── runtime-cell/             VM 런타임 (데몬, 스코프 설정 등)
```

</details>

<details>
<summary>4. 파일로 보이지 않는 영역 — 런타임 관리</summary>

```text
보안 저장소 (Secure Vault)     웹사이트 로그인, API 키, OAuth 연결
                              도우미에는 임시 값(surrogate)만 전달됨
예약 작업 (cron)               런타임이 스케줄·실행·결과 전달 관리
승인 (permissions)             권한 요청·승인 기록
브라우저                       쿠키·세션·탭 상태
대화 기록                      메인 채팅·사이드 채팅
목표·추적 상태                 Goals 탭 데이터
```

</details>

<details>
<summary>5. silent_sdk 백업 위치 (desktop 정본)</summary>

```text
tools/muse/
├── tailscale-api/            Tailscale 맞춤 커넥터 소스
├── agentpeerchat/            맞춤 커넥터 백업 (주소 플레이스홀더화)
├── discord-bot/              맞춤 커넥터 백업
├── pickle-remote-bridge/     맞춤 커넥터 백업
├── reason-network/           맞춤 커넥터 백업
├── slack-bot/                맞춤 커넥터 백업
├── leet_prefix.py            leet 접두어 공통 함수 (Python판)
├── skills/                   자체 제작 스킬 5개 백업
└── private-backup/           메모리 파일 백업 (gitignore, 커밋 금지)
```

</details>
</details>

## 사용자구조

Muse가 직접 관리하는 영역만 정리한다.

## 1. 지침·메모리 (홈 루트)

```text
/home/hatch/
├── AGENTS.md                 silent_sdk 지침 동기화본
├── SOUL.md                   페르소나
├── IDENTITY.md               이름·정체성
├── USER.md                   사용자 정보
├── TOOLS.md                  도구 메모
├── HEARTBEAT.md              하트비트 설정
├── PROACTIVE_PREFERENCES.md  능동 메시지 선호
├── MEMORY.md                 장기 메모리 정본
└── memory/
    ├── 2026-12-10.md         날짜별 기록
    ├── topics/               주제별 상세
    ├── people/               사람 기록
    ├── groups/               그룹 기록
    ├── products/             상품 기록
    ├── shopping/             쇼핑 기록
    └── log/                 로그
```

## 2. 맞춤 확장 (workspace)

```text
~/workspace/
├── custom-connectors/        맞춤 커넥터 6개
│   └── custom.<이름>/
│       ├── CONNECTOR.md      커넥터 운용 문서
│       ├── connector.yaml    설명자
│       └── bin/              도우미 스크립트
├── custom-skills/            맞춤 스킬 34개
│   └── <이름>/
│       ├── SKILL.md          스킬 절차
│       └── skill.yaml        설명자
├── goals/                    목표별 작업 폴더 92개
│   └── <목표>/
│       ├── GOAL.md           목표 노트
│       ├── files/            사용자에게 보이는 문서
│       └── hidden_files/     내부 기록
└── your_files/               사용자에게 전달하는 파일
```

| 도구 | 설명 |
| --- | --- |
| `muse/tailscale-api` | Muse 맞춤 커넥터. Tailscale tailnet 장비 목록·온라인 상태 읽기 전용 조회 |
| `muse/slack-bot` | Muse 맞춤 커넥터 백업. Slack 봇 |
| `muse/reason-network` | Muse 맞춤 커넥터 백업. Reason Network MCP |
| `muse/pickle-remote-bridge` | Muse 맞춤 커넥터 백업. Pickle 원격 MCP 브리지 |
| `muse/discord-bot` | Muse 맞춤 커넥터 백업. Discord 봇 |
| `muse/agentpeerchat` | Muse 맞춤 커넥터 백업. AgentPeerChat API |


## 3. silent_sdk 백업 (desktop 정본)

```text
tools/muse/
├── tailscale-api/            Tailscale 맞춤 커넥터 소스
├── agentpeerchat/            맞춤 커넥터 백업 (주소 플레이스홀더화)
├── discord-bot/              맞춤 커넥터 백업
├── pickle-remote-bridge/     맞춤 커넥터 백업
├── reason-network/           맞춤 커넥터 백업
├── slack-bot/                맞춤 커넥터 백업
├── leet_prefix.py            leet 접두어 공통 함수 (Python판)
├── skills/                   자체 제작 스킬 5개 백업
└── private-backup/           메모리 파일 백업 (gitignore, 커밋 금지)
```

- 맞춤 커넥터·스킬 운용본은 VM에, 소스 백업은 silent_sdk `tools/muse/`에 둔다.
- 개인 주소는 백업본에서 플레이스홀더로 바꾼다. 복원할 때 실제 주소로 되돌린다.
- 자격증명은 Muse 보안 저장소(Secure Vault)에 등록한다. 비밀값 취급 규칙은 [muse.md §1](../../docs/agent/rules/agents/muse.md#1-환경보안-경계)에 있다.

## 프롬프트 주입 순서

```text
[system]    역할·안전 규칙·도구 정의(system_prompt.md)
[developer] 운용 지침·목표·스킬·커넥터 목록(파일 없음)
[user]      작업 규칙(AGENTS.md)
[user]      페르소나(SOUL.md)
[user]      도구 메모(TOOLS.md)
[user]      정체성(IDENTITY.md)
[user]      사용자 정보(USER.md)
[user]      장기 메모리(MEMORY.md)
[user]      사람 목록(memory/people/INDEX.md)
[user]      그룹 목록(memory/groups/INDEX.md)
[user]      정렬 합성(dreams/alignment/derived/ALIGNMENT_SYNTHESIS.md)
[user]      능동 메시지 선호(PROACTIVE_PREFERENCES.md)
[user]      저장된 로그인 목록(파일 없음)
[user]      최근 채팅 목록·브라우저 상태(파일 없음)
[user]      대화 이력(파일 없음)
[user]      현재 메시지·시각 태그(파일 없음)
```
