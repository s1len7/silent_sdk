---
name: writing-for-agents
description: 에이전트가 읽는 문서(SKILL.md·AGENTS.md·포인터 문서)를 쓰거나 고칠 때 쓰는 작성 원칙. 컨텍스트 부담·정보 계층·progressive disclosure·leading word·pruning을 점검할 때 사용.
license: MIT
metadata:
  author: mattpocock
  origin: external
  source: https://github.com/mattpocock/skills
---

# writing-for-agents

이 스킬은 [mattpocock/skills](https://github.com/mattpocock/skills)의 `skills/productivity/writing-for-agents/` 경로를 커밋 `558baad362af1352fb24c7998d758ba15ed8d581`(2026-12-28, v1.3.2)에서 **수정 없이** 가져온 외부 스킬이다(MIT). 출처·검토 내역은 [UPSTREAM.md](UPSTREAM.md), 라이선스 원문은 [LICENSE](LICENSE)에 있다.

## 읽는 법

- **절차 원문**: [upstream/SKILL.md](upstream/SKILL.md)을 먼저 읽고 그대로 따른다. 원문은 영어다.
- **`SKILL_DIR` = `upstream/`**: 원문이 `SKILL_DIR/...`나 같은 폴더의 참고 파일을 가리키면 모두 `.agents/skills/writing-for-agents/upstream/` 아래 경로다.
- **원문을 고치지 않는다.** 빠진 점·충돌·버그를 발견하면 사용자에게 알리고 [UPSTREAM.md](UPSTREAM.md)에 기록만 남긴다.
- **충돌 시**: 원문과 저장소 규칙([AGENTS.md](../../../AGENTS.md), [.agents/rules](../../rules/README.md))이 다르면 저장소 규칙을 따르고 충돌을 보고한다.
- **저장소 적용**: 새 스킬 작성 절차는 [skill-creator](../skill-creator/SKILL.md), 문서 통합 기준은 [doc-refactor](../doc-refactor/SKILL.md)와 함께 본다. 이 저장소의 스킬 본문은 한글, 외부 스킬 원문은 `upstream/`에 영어 그대로 둔다.
- **원문 참고 파일**: frontmatter·호출 방식·라우터 스킬은 [upstream/SKILL-MECHANICS.md](upstream/SKILL-MECHANICS.md)를 본다.
