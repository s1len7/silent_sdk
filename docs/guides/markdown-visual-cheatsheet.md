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
