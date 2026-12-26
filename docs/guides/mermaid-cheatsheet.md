# GitHub Mermaid 치트시트

> GitHub 웹(Markdown 파일 · Issues · Pull Requests · Discussions · Wiki)에서 **자동으로 실시간 렌더링되는 Mermaid 문법**만 모아 복사해 바로 쓸 수 있게 정리한 치트시트다.
> Markdown 전체 시각 문법(Alerts · `<details>` · `<pre>` 트리 · 수식)은 [markdown-visual-cheatsheet.md](markdown-visual-cheatsheet.md)를 본다.

> [!NOTE]
> GitHub은 **기본 내장 Mermaid 렌더러**를 사용한다 (2026-12 외부 실측 기준 **v12.3.0**). 현재 GitHub이 사용 중인 정확한 Mermaid 버전은 아래 블록을 문서나 미리보기에 붙여 넣어 확인할 수 있다.
> ```mermaid
> info
> ```
> 공식 안내: [GitHub Docs — Creating diagrams](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/creating-diagrams)
> 버전·제한 참고: [Mermaid on GitHub (2026-12)](https://simplify-software.org/blog/mermaid-github)

---

## 빠른 선택 표

| 목적 | 다이어그램 타입 | GitHub 자동 렌더링 (12.3.0) |
| --- | --- | --- |
| 흐름 · 아키텍처 · 분기 | `flowchart` | 안정 지원 |
| 호출 · 메시지 순서 | `sequenceDiagram` | 안정 지원 |
| 상태 전이 | `stateDiagram-v2` | 안정 지원 |
| 클래스 · 모듈 구조 | `classDiagram` | 안정 지원 |
| DB · 데이터 관계 | `erDiagram` | 안정 지원 |
| **유스케이스 (UML)** | **`usecase-beta`** | **지원 (v12.0+, v13은 `usecase`)** |
| 일정 · 로드맵 | `gantt` | 안정 지원 |
| 비율 차트 | `pie` | 안정 지원 |
| Git 브랜치 · 머지 흐름 | `gitGraph` | 안정 지원 |
| 아이디어 · 계층 정리 | `mindmap` | 안정 지원 |
| 시점 · 변경 이력 | `timeline` | 안정 지원 |
| 우선순위 4사분면 | `quadrantChart` | 안정 지원 |
| 사용자 경험 흐름 | `journey` | 안정 지원 |
| 막대 · 꺾은선 차트 | `xychart-beta` | 지원 (`info`로 버전 확인 후 사용) |

---

## 1. 흐름도 (`flowchart`)

### 1-1. 기본 + 직각 선 (`stepAfter`) + `subgraph` + 스타일

```mermaid
%%{init: {'flowchart': {'curve': 'stepAfter'}}}%%
flowchart TD
    subgraph Client["입구"]
        D["Discord #일반"]
        S["Slack #main-hub"]
    end

    R{{"OpenAgentRelay"}}
    A([에이전트 실행])
    OK[(로그 저장)]
    ERR["오류 보고"]

    D -->|"봇 멘션"| R
    S -.->|"폴링"| R
    R --> A
    A -->|"exit 0"| OK
    A ==>|"실패"| ERR

    classDef warn fill:#fff3cd,stroke:#d39e00,color:#333
    class ERR warn
```

### 1-2. 노드 모양 · 화살표 치트 표

| 문법 | 모양 / 의미 |
| --- | --- |
| `A[텍스트]` | 사각형 |
| `A(텍스트)` | 둥근 사각형 |
| `A([텍스트])` | 캡슐(시작/끝) |
| `A{텍스트}` | 마름모(조건 분기) |
| `A{{텍스트}}` | 육각형(준비/중계) |
| `A[(텍스트)]` | 원통(저장소/DB) |
| `A --> B` | 실선 화살표 |
| `A -.-> B` | 점선 화살표 |
| `A ==> B` | 굵은 화살표 |
| `A --- B` | 화살표 없는 연결선 |
| `A -- 라벨 --> B` | 라벨 있는 화살표 |

---

## 2. 시퀀스 다이어그램 (`sequenceDiagram`)

```mermaid
sequenceDiagram
    actor U as silent님
    participant D as Discord #일반
    participant R as OpenAgentRelay
    participant A as Agent

    U->>D: @봇 작업 요청
    D->>R: 메시지 전달
    activate R
    R->>A: 실행 호출
    alt 성공
        A-->>R: 결과 반환
        R-->>D: 답글 전송
    else 실패
        A-->>R: HTTP 502 / Timeout
        R-->>D: 오류 로그 출력
    end
    deactivate R
    Note over D,R: 5분 0토큰 폴링은 별도 주기로 동작
```

- `->>`: 실선 요청, `-->>`: 점선 응답, `-x`: 실패/차단 표기
- `loop`, `opt`, `alt`/`else`, `par`/`and` 블록 지원

---

## 3. 상태 다이어그램 (`stateDiagram-v2`)

```mermaid
stateDiagram-v2
    [*] --> pending: 작업 등록
    pending --> running: 실행 시작
    state running {
        [*] --> call_llm
        call_llm --> tool_use: 도구 필요
        tool_use --> call_llm: 결과 수신
    }
    state check <<choice>>
    running --> check
    check --> done: 정상 완료
    check --> blocked_human: 사람 승인 필요
    check --> waiting_reset: 한도 소진
    waiting_reset --> pending: 리셋 시각 도달
    blocked_human --> pending: 승인 완료
    done --> [*]
```

---

## 4. 클래스 다이어그램 (`classDiagram`)

```mermaid
classDiagram
    class RelayBridge {
        +String profile
        +Int intervalSec
        +poll() List~Message~
        +reply(msgId, text) void
    }
    class DiscordBridge {
        +String channelId
        +sendEmbed() void
    }
    class AgentAdapter {
        <<interface>>
        +run(prompt) Result
    }
    RelayBridge <|-- DiscordBridge : 상속
    RelayBridge --> AgentAdapter : 의존
```

| 관계 기호 | 의미 |
| --- | --- |
| `<|--` | 상속 |
| `*--` | 합성 (생명주기 종속) |
| `o--` | 집합 (독립 소유) |
| `-->` | 단방향 연관 |
| `..|>` | 인터페이스 구현 |

---

## 5. ER 다이어그램 (`erDiagram`)

```mermaid
erDiagram
    AGENT ||--o{ RUN : executes
    AGENT ||--o{ SKILL : uses
    RUN ||--o{ APPROVAL : requests
    AGENT {
        string id PK
        string name
        string model
    }
    RUN {
        string id PK
        string agent_id FK
        string status
    }
```

| 카디널리티 | 의미 |
| --- | --- |
| `||--||` | 1 : 1 |
| `||--o{` | 1 : 0..N |
| `||--|{` | 1 : 1..N |
| `}o--o{` | 0..N : 0..N |

---

## 6. 간트 차트 (`gantt`)

```mermaid
gantt
    title 작업 일정 예시
    dateFormat YYYY-MM-DD
    section 문서화
        구조 리팩토링     :done, a1, 2026-12-24, 1d
        Mermaid 치트시트  :active, a2, after a1, 1d
    section 구현
        공유 맥락 1단계   :crit, b1, after a2, 2d
        테스트 및 검증    :b2, after b1, 1d
```

- 상태 태그: `done`, `active`, `crit` (강조), `milestone`

---

## 7. 원형 차트 (`pie`)

```mermaid
pie showData
    title 문서 비중 예시
    "architecture" : 67
    "guides" : 13
    "기타" : 20
```

---

## 8. Git 브랜치 그래프 (`gitGraph`)

```mermaid
gitGraph
    commit id: "init"
    branch feat/mermaid-guide
    checkout feat/mermaid-guide
    commit id: "add cheatsheet"
    commit id: "link readme"
    checkout main
    merge feat/mermaid-guide tag: "v1.0"
```

---

## 9. 마인드맵 (`mindmap`)

```mermaid
mindmap
  root((silent_sdk))
    문서
      AGENTS.md
      .agents/rules
      docs/guides
    브리지
      Discord
      Slack
      AgentPeerChat
    자동화
      pre-commit hooks
      static-checks CI
```

---

## 10. 타임라인 (`timeline`)

```mermaid
timeline
    title 주요 전환 이력
    2026-12-21 : Slack 에이전트 팀 구성
    2026-12-23 : slack-relay 통합 · 다중 봇 전환
    2026-12-24 : AgentPeerChat · peerchat-relay 연동
    2026-12-25 : Discord #일반 실연동 · 문서 리팩토링
```

---

## 11. 4사분면 차트 (`quadrantChart`)

```mermaid
quadrantChart
    title 개선 작업 우선순위
    x-axis 낮은 효과 --> 높은 효과
    y-axis 높은 비용 --> 낮은 비용
    quadrant-1 바로 진행
    quadrant-2 나중에 검토
    quadrant-3 보류
    quadrant-4 계획 후 진행
    "shared-context 1단계": [0.85, 0.72]
    "aside 10054 점검": [0.68, 0.80]
    "ci-doctor 추가": [0.52, 0.65]
    "외부 SVG 파이프라인": [0.30, 0.25]
```

---

## 12. 사용자 여정 (`journey`)

```mermaid
journey
    title 에이전트 협업 흐름
    section 요청
      지시 입력: 5: silent님
      채널 수신: 4: Discord
    section 실행
      릴레이 전달: 4: OpenAgentRelay
      응답 오류 발생: 2: Agent
    section 마무리
      로그 확인 및 수정: 5: Pickle
```

---

## 13. 막대 · 선 차트 (`xychart-beta`)

> [!WARNING]
> `xychart-beta`는 GitHub에 배포된 Mermaid 버전에 따라 렌더링이 달라질 수 있다. 깨지면 먼저 `` ```mermaid `` 블록에 `info`를 넣어 버전을 확인한다.

```mermaid
xychart-beta
    title "테스트 통과 추이 (예시)"
    x-axis ["1차", "2차", "3차", "4차"]
    y-axis "통과 수" 200 --> 260
    bar [227, 238, 245, 254]
    line [227, 238, 245, 254]
```

---

## 14. 유스케이스 다이어그램 (`usecase-beta`)

> [!IMPORTANT]
> Mermaid **v12.0.0+**에서 추가된 문법이다. GitHub(v12.3.0)에서는 **`usecase-beta`**를 사용한다 (`usecase` 단독 키워드는 v13 정식 도입).
> 각 구문은 **한 줄에 하나씩** 쓰고, 세미콜론(`;`)으로 이어 붙이지 않는다.

```mermaid
usecase-beta
direction LR
actor U("silent님")
actor M("Muse")

systemBoundary sd["silent_sdk"]
    Chat("Discord #일반 대화")
    Approve("도구 승인")
    Audit[로그 점검]
    Alert("오류 알림")
end

U --> Chat
Chat ..> : include Approve
Alert ..> : extend Chat
M --> Audit
```

- `actor ID("표시명")`: 액터 (생략 시 타원형 유스케이스로 처리되므로 반드시 명시)
- `ID("이름")`: 타원형 유스케이스, `ID[이름]`: 사각형 유스케이스
- `..> : include`, `..> : extend`, `--|>`: UML 포함 · 확장 · 일반화
- 공식 문서: [Mermaid — Use case diagrams](https://mermaid.js.org/syntax/usecase)

---

## 15. GitHub Mermaid 12.3.0 추가 지원 범위 & 제한

### 15-1. 추가 다이어그램 타입 (2026-12 외부 실측 기준)

기본형 기준으로 GitHub v12.3.0에서 렌더링되는 Mermaid 12 / beta 타입들:
- `agentflow-beta` (v12 신규)
- `architecture-beta` (내장 아이콘 `cloud` · `database` · `disk` · `server`만 지원)
- `radar-beta` · `treemap-beta` · `venn-beta`
- `ishikawa-beta` · `cynefin-beta` · `railroad-beta` · `treeview-beta` · `wardley-beta` · `swimlane-beta` · `eventmodeling-beta`

### 15-2. 기능별 지원 여부 & 하드 제한

| 항목 | GitHub 12.3.0 상태 |
| --- | --- |
| 테마 (`theme: forest` / `base` + `themeVariables`) · 다크 모드 | 지원 |
| 레이아웃 `layout: elk` · `look: handDrawn` | 지원 |
| 새 노드 모양 `A@{ shape: cyl }` | 지원 (`A`와 `@{` 사이 **공백 금지**) |
| HTML 태그(`<b>`, `<i>`) · Markdown 문자열 ``"`**bold**`"`` | 지원 |
| `click B "https://..."` 링크 | 지원 |
| 외부 아이콘팩 (`logos:aws-lambda`, Font Awesome `fa:fa-user`) | **미지원** (물음표 또는 텍스트만 표시) |
| 다이어그램 내부 수식 (`A["$$x^2$$"]`) | **미지원** (빈 상자로 표시) |
| 최대 텍스트 길이 | **50,000자** (`Maximum text size in diagram exceeded`) |
| 최대 엣지(링크) 수 | **500개** (설정으로 늘릴 수 없음) |
| 에러 메시지 줄 번호 | 실제 코드블록 줄 번호보다 **+2 크게** 표시됨 |

---

## GitHub에서 자주 깨지는 실수 & 회피법

| 증상 | 원인 | 해결 |
| --- | --- | --- |
| `Parse error` | 노드 텍스트에 `( )`, `[ ]`, `:`, `/` 포함 | 텍스트를 큰따옴표로 감싼다: `A["예시 (v1)"]` |
| `usecase` 키워드 실패 | v12에서는 `usecase-beta`만 인식 | `usecase-beta`로 교체 |
| `A @{ shape: cyl }` 에러 | 12.3.0에서는 `@{` 앞 공백 불허 | `A@{ shape: cyl }`로 붙여 씀 |
| 꺾쇠 텍스트가 사라짐 | `<subdir>` 등이 HTML 태그로 해석됨 | `&lt;subdir&gt;`로 이스케이프 |
| `end` 노드 에러 | `end`는 예약어 | `END_NODE["end"]`처럼 ID를 바꿈 |
| 줄바꿈 안 됨 | `\n`이 그대로 보임 | `<br/>` 사용 |
| 미리보기와 GitHub이 다름 | 타사 Mermaid 플러그인·구버전 렌더러 | GitHub 웹 미리보기에서 `info`로 버전 확인 |
| 너무 복잡해 안 읽힘 | 한 다이어그램에 노드 20개 이상 | `subgraph` 또는 문서별 분리 |

---

## 작성 원칙 (방향 표기)

- **화살표 방향 필수**: 리버스 프록시·MCP·웹훅·API 경계선은 무화살표(`---`) 대신 **단방향(`-->`, 요청/흐름 기준) 또는 양방향(`<-->`)**을 반드시 명시한다.
  - 예: `Pickle -->|"HTTPS /mcp"| NAS -->|"HTTP :8790"| Desktop` (요청 방향 기준)
- **배치 순서 고정**: `flowchart LR`에서 열 순서를 고정해야 하면 `subgraph`로 묶는다 (`사용자 → 단말·홈 → 클라우드 AI`).
