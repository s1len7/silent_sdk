---
name: audit-rules
description: 지침서에서 규칙·스킬로 이어지는 트리거 구멍을 점검한다 (`/audit-rules`).
metadata:
  author: silent
  origin: custom
---

# `/audit-rules`

루트 진입 문서(`AGENTS.md`·`SOUL.md`·`IDENTITY.md`·`USER.md`·`TOOLS.md`·`SECURITY.md`)의 지시와 `.silent/rules/`, `.agents/skills/` 연결이 실제로 열리는지 점검한다. 읽기 전용이다.

1. `AGENTS.md`의 `언제 열 것` 항목마다 가리키는 파일이 존재하는지, 경로가 맞는지 확인한다.
2. 규칙·스킬 파일 중 어느 지침에서도 열리지 않는 고아 파일을 찾는다.
3. 같은 내용을 두 곳에 적은 중복과, 서로 어긋나는 지시를 찾는다.
4. 보고 형식: 구멍·중복·충돌을 나눠 파일과 줄을 붙여 나열한다. 수정은 승인 후에만 한다.
