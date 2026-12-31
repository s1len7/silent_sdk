---
name: tdd
description: 테스트 우선(red-green-refactor)으로 기능을 만들거나 버그를 고칠 때 쓰는 TDD 절차. seam 정하기·테스트 품질·mocking 기준·안티패턴(tests.md·mocking.md) 참고에 사용.
license: MIT
metadata:
  author: mattpocock
  origin: external
  source: https://github.com/mattpocock/skills
---

# tdd

이 스킬은 [mattpocock/skills](https://github.com/mattpocock/skills)의 `skills/engineering/tdd/` 경로를 커밋 `558baad362af1352fb24c7998d758ba15ed8d581`(2026-12-28, v1.3.2)에서 **수정 없이** 가져온 외부 스킬이다(MIT). 출처·검토 내역은 [UPSTREAM.md](UPSTREAM.md), 라이선스 원문은 [LICENSE](LICENSE)에 있다.

## 읽는 법

- **절차 원문**: [upstream/SKILL.md](upstream/SKILL.md)을 먼저 읽고 그대로 따른다. 원문은 영어다.
- **`SKILL_DIR` = `upstream/`**: 원문이 `SKILL_DIR/...`나 같은 폴더의 참고 파일을 가리키면 모두 `.agents/skills/tdd/upstream/` 아래 경로다.
- **원문을 고치지 않는다.** 빠진 점·충돌·버그를 발견하면 사용자에게 알리고 [UPSTREAM.md](UPSTREAM.md)에 기록만 남긴다.
- **충돌 시**: 원문과 저장소 규칙([AGENTS.md](../../../AGENTS.md), [.agents/rules](../../rules/README.md))이 다르면 저장소 규칙을 따르고 충돌을 보고한다.
- **저장소 규칙**: 이 저장소의 시험·진단 절차는 [test-method](../test-method/SKILL.md)를 먼저 따르고, 테스트 실행은 `python3 -m unittest discover -s tests`다. 원문이 `codebase-design` 스킬을 호출하라고 하면 [codebase-design/SKILL.md](../codebase-design/SKILL.md)를 읽는다.
