# GitHub Markdown 시각 문법 치트시트

> `silent_sdk` 문서를 작성할 때 복사해 바로 쓸 수 있는 **GitHub 네이티브 렌더링** 문법과 실제 예제 모음이다.
> PNG 이미지 커밋 대신 텍스트 기반 다이어그램·표·접기 박스를 우선 사용한다.
> Mermaid 12.3.0 전용 상세 치트시트(`usecase-beta` 포함 14종 · 제한)는 [mermaid-cheatsheet.md](mermaid-cheatsheet.md)를 본다.

## 빠른 선택 표

| 목적 | 추천 문법 | GitHub 실시간 렌더링 |
| --- | --- | --- |
| 계층·흐름도 | `mermaid` (`flowchart` + `stepAfter`) | 지원 |
| 호출·메시지 순서 | `mermaid` (`sequenceDiagram`) | 지원 |
| 상태 전이 | `mermaid` (`stateDiagram-v2`) | 지원 |
| 데이터/테이블 관계 | `mermaid` (`erDiagram`) | 지원 |
| 브랜치·커밋 흐름 | `mermaid` (`gitGraph`) | 지원 |
| 강조·주의 박스 | GitHub Alerts (`> [!NOTE]` 등) | 지원 |
| 긴 로그·예시 접기 | `<details><summary>` | 지원 |
| 클릭 가능한 폴더 트리 | `<pre>` + `<a>` | 지원 |
| 변경 전/후 비교 | `diff` 코드블록 | 지원 |
| 수식 | `math` 코드블록 / `$...$` | 지원 |
| 외부 다이어그램 툴 | D2 · PlantUML · Excalidraw | **미지원** (사전 SVG 변환 필요) |

---

## 1. Mermaid — 직각 계층 흐름도 (`flowchart` + `stepAfter`)

```mermaid
%%{init: {'flowchart': {'curve': 'stepAfter'}}}%%
flowchart TD
    G["사용자 전역 (~/)"] --> P["프로젝트 루트 (AGENTS.md · .agents/)"]
    P --> S["서브디렉토리 (&lt;subdir&gt;/)"]
```

---

## 2. Mermaid — 호출 순서 (`sequenceDiagram`)

```mermaid
sequenceDiagram
    participant U as silent님
    participant S as Slack #main-hub
    participant P as Pickle
    participant M as Muse
    U->>S: 작업 지시
    P->>S: 스레드 확인·진행
    M-->>S: desktop 실기기 결과 보고
```

---

## 3. Mermaid — 상태 전이 (`stateDiagram-v2`)

```mermaid
stateDiagram-v2
    [*] --> waiting_reset: 한도 소진
    waiting_reset --> running: 리셋 시각 도달
    running --> done: 완료
    running --> blocked_human: 사람 확인 필요
```

---

## 4. Mermaid — 데이터 관계 (`erDiagram`)

```mermaid
erDiagram
    AGENT ||--o{ SKILL : uses
    AGENT ||--o{ RULE : follows
    REPO ||--|{ AGENT : configures
```

---

## 5. GitHub Alerts (콜아웃 박스)

> [!NOTE]
> 참고 정보나 배경 설명을 가볍게 강조할 때 쓴다.

> [!TIP]
> 더 편한 방법이나 단축 팁을 적을 때 쓴다.

> [!IMPORTANT]
> 놓치면 실수하기 쉬운 필수 조건을 적을 때 쓴다.

> [!WARNING]
> 동작 변경·호환성 주의가 필요한 내용을 적을 때 쓴다.

> [!CAUTION]
> 데이터 손실·보안 위험 등 강한 경고에 쓴다.

---

## 6. 접기 박스 (`<details>`)

<details>
<summary>긴 로그·상세 예시 펼치기</summary>

```text
여기에 평소엔 접어 둘 긴 출력이나 참고 표를 넣는다.
```

</details>

---

## 7. 클릭 가능한 수직 트리 (`<pre>` + `<a>`)

<pre>
silent_sdk/
├─ <a href="../../AGENTS.md">AGENTS.md</a>
├─ <a href="../../.agents/README.md">.agents/</a>
│  ├─ <a href="../../.agents/rules/legal-reference.md">rules/legal-reference.md</a>
│  └─ skills/
└─ <a href="../README.md">docs/</a>
</pre>

---

## 8. 변경 전/후 비교 (`diff`)

```diff
- const oldPath = "C:\\Users\\<user>\\tools\\old";
+ const newPath = process.env.TOOL_PATH || "tools/new";
```

---

## 9. 수식 (`math`)

```math
\text{추정 토큰} \approx \text{문자 수} \times 4.5
```

---

## 10. 외부 다이어그램 툴 (참고 링크만 — GitHub 실시간 렌더링 불가)

> [!WARNING]
> 아래 툴들은 **GitHub 웹 Markdown에서 실시간으로 렌더링되지 않는다.**
> 저장소에서 쓰려면 로컬 또는 GitHub Actions에서 **`.svg`** 파일로 미리 변환해 링크해야 한다.

| 툴 | 특징 | 공식 사이트 |
| --- | --- | --- |
| **D2** | 코드로 깔끔한 직각·계층 아키텍처 SVG 생성 | https://d2lang.com |
| **PlantUML** | UML·시퀀스·컴포넌트 다이어그램 | https://plantuml.com |
| **Excalidraw** | 손그림 스타일 화이트보드·구조도 (SVG 내보내기) | https://excalidraw.com |

---

## 11. SVG — 좌표 고정 그림 (파일 참조)

Mermaid 자동 배치로 모양을 고정할 수 없을 때 쓴다. 노드와 화살표 좌표를 직접 찍으므로 합류 레일 같은 모양을 정확히 만들 수 있지만, 노드를 추가하면 좌표를 다시 계산해야 한다.

> [!IMPORTANT]
> SVG는 `.svg` 파일로 저장소에 두고 이미지로 참조한다. Markdown 안에 `<svg>...</svg>`를 직접 붙여 넣으면 GitHub가 제거한다.

### 넣는 법

```markdown
![설명](images/파일.svg)

<!-- 크기 조절 -->
<img src="images/파일.svg" width="480" alt="설명">

<!-- 다크 모드: 배경·글자 색만 바꾼 파일을 따로 둔다 -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/파일-dark.svg">
  <img src="images/파일.svg" alt="설명">
</picture>
```

### 기본 뼈대

```xml
<svg xmlns="http://www.w3.org/2000/svg" width="640" height="760" viewBox="0 0 640 760" font-family="'Segoe UI', 'Malgun Gothic', sans-serif">
  <defs>
    <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M0,0 L10,5 L0,10 z" fill="#0969da"/>
    </marker>
  </defs>
  <rect width="640" height="760" fill="#ffffff"/>
  <!-- 도형·선·글자를 여기에 그린다. 화살표 끝에는 marker-end="url(#ah)"를 붙인다 -->
</svg>
```

화살촉은 `<marker>`로 한 번 정의하고, 화살표마다 `marker-end="url(#ah)"`로 재사용한다.

### 도형 치트

| 용도 | 코드 | 비고 |
| --- | --- | --- |
| 시작·종료 캡슐 | `<rect x="170" y="20" width="180" height="44" rx="22"/>` | `rx`를 높이의 절반으로 |
| 처리 단계 | `<rect x="150" y="210" width="220" height="46" rx="8"/>` | 모서리만 살짝 둥글게 |
| 판단 마름모 | `<polygon points="260,90 420,132 260,174 100,132"/>` | 위·오른쪽·아래·왼쪽 꼭짓점 순 |
| 직각 꺾임 선 | `<path d="M520,132 L520,702 L352,702" fill="none" stroke="#0969da" stroke-width="2"/>` | `M` 시작, `L` 직선. 선은 `fill="none"` 필수 |
| 가운데 정렬 글자 | `<text x="260" y="43" text-anchor="middle" dominant-baseline="middle">시작</text>` | 가로·세로 모두 중심 기준 |
| 색·굵기 | `fill` 배경색, `stroke` 테두리색, `stroke-width` 테두리 굵기 | 도형마다 직접 지정 |

### 직각 화살표와 합류 레일

Mermaid는 분기 화살표가 각각 종료로 들어가서 한 줄로 합쳐지지 않는다. SVG는 오른쪽에 세로 레일을 하나 긋고 분기를 거기에 닿게 해서 합류를 표현한다.

```xml
<!-- 합류 레일: 오른쪽 세로선 하나로 모아 종료 오른쪽으로 꺾어 넣는다 -->
<path d="M520,132 L520,702 L352,702" fill="none" stroke="#0969da" stroke-width="2" marker-end="url(#ah)"/>
<!-- 아니오 세 갈래: 화살촉 없이 레일에 닿게만 긋는다 -->
<path d="M420,132 L520,132" fill="none" stroke="#0969da" stroke-width="2"/>
<path d="M420,332 L520,332" fill="none" stroke="#0969da" stroke-width="2"/>
<path d="M420,532 L520,532" fill="none" stroke="#0969da" stroke-width="2"/>
```

화살촉은 레일 끝에만 붙인다. 본류 화살표는 종료 노드 위로, 레일 화살표는 종료 노드 오른쪽으로 따로 들어가게 하면 겹치지 않는다.

### 실전 예시

![지침·규칙·스킬 추가 플로우차트](images/guideline-rule-skill-flowchart.svg)

위 그림이 합류 레일을 쓴 예시다. "아니오" 세 갈래가 오른쪽 세로선 하나로 합류해 종료로 들어간다.

### GitHub에서 안 되는 것

| 항목 | 결과 | 대신 |
| --- | --- | --- |
| Markdown 안 인라인 `<svg>` | 제거됨 | `.svg` 파일을 이미지로 참조 |
| `<script>`·클릭 동작 | 동작하지 않음 | 정적 그림으로만 사용 |
| 외부 폰트·이미지 참조 | 불러오지 않음 | 시스템 폰트 이름만 지정, 그림은 도형으로 직접 |
| `<foreignObject>` (HTML 끼워 넣기) | 표시되지 않음 | `<text>`·`<rect>` 등 순수 SVG 요소만 |

글자는 보는 사람 기기의 폰트로 그려지므로 폰트에 따라 폭이 조금 달라질 수 있다. 글자가 도형에 꽉 차게 배치하지 말고 여유를 둔다.
