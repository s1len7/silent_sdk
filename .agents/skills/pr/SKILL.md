---
name: pr
description: PR 본문을 작성할 때 쓰는 템플릿. Summary(가장 작은 도식·요약), Evidence(전후 증거), Merge Danger(되돌리기 가능성·영향 범위)로 구성한다.
license: MIT
metadata:
  author: mattpocock
  origin: external
  source: https://github.com/mattpocock/skills
---

# pr

이 스킬은 [mattpocock/skills](https://github.com/mattpocock/skills)의 `skills/engineering/pr/` 경로를 커밋 `558baad362af1352fb24c7998d758ba15ed8d581`(2026-12-28, v1.3.2)에서 **수정 없이** 가져온 외부 스킬이다(MIT). 출처·검토 내역은 [UPSTREAM.md](UPSTREAM.md), 라이선스 원문은 [LICENSE](LICENSE)에 있다.

## 읽는 법

- **절차 원문**: [upstream/SKILL.md](upstream/SKILL.md)을 먼저 읽고 그대로 따른다. 원문은 영어다.
- **`SKILL_DIR` = `upstream/`**: 원문이 `SKILL_DIR/...`나 같은 폴더의 참고 파일을 가리키면 모두 `.agents/skills/pr/upstream/` 아래 경로다.
- **원문을 고치지 않는다.** 빠진 점·충돌·버그를 발견하면 사용자에게 알리고 [UPSTREAM.md](UPSTREAM.md)에 기록만 남긴다.
- **충돌 시**: 원문과 저장소 규칙([AGENTS.md](../../../AGENTS.md), [.agents/rules](../../rules/README.md))이 다르면 저장소 규칙을 따르고 충돌을 보고한다.
- **저장소 적용**: PR 생성·검증은 [github-control](../github-control/SKILL.md)을 따르고, 본문은 `gh pr create --body-file`로 넘기는 UTF-8 파일에 쓴다.
- **출처 크레딧**: 원저자 크레딧은 [upstream/CREDITS.md](upstream/CREDITS.md)에 있다(Humanlayer `show-me` 스킬의 Summary 시각화 부분).
