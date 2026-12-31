---
name: code-review
description: 기준점(커밋·브랜치·태그) 이후 변경을 Standards(저장소 표준 준수)와 Spec(요구사항 일치) 두 축으로 병렬 리뷰해 나란히 보고할 때 쓴다. '이 브랜치/PR 리뷰해 줘', 'X 이후 리뷰' 요청에 사용.
license: MIT
metadata:
  author: mattpocock
  origin: external
  source: https://github.com/mattpocock/skills
---

# code-review

이 스킬은 [mattpocock/skills](https://github.com/mattpocock/skills)의 `skills/engineering/code-review/` 경로를 커밋 `558baad362af1352fb24c7998d758ba15ed8d581`(2026-12-28, v1.3.2)에서 **수정 없이** 가져온 외부 스킬이다(MIT). 출처·검토 내역은 [UPSTREAM.md](UPSTREAM.md), 라이선스 원문은 [LICENSE](LICENSE)에 있다.

## 읽는 법

- **절차 원문**: [upstream/SKILL.md](upstream/SKILL.md)을 먼저 읽고 그대로 따른다. 원문은 영어다.
- **`SKILL_DIR` = `upstream/`**: 원문이 `SKILL_DIR/...`나 같은 폴더의 참고 파일을 가리키면 모두 `.agents/skills/code-review/upstream/` 아래 경로다.
- **원문을 고치지 않는다.** 빠진 점·충돌·버그를 발견하면 사용자에게 알리고 [UPSTREAM.md](UPSTREAM.md)에 기록만 남긴다.
- **충돌 시**: 원문과 저장소 규칙([AGENTS.md](../../../AGENTS.md), [.agents/rules](../../rules/README.md))이 다르면 저장소 규칙을 따르고 충돌을 보고한다.
- **저장소 적용**: 이 저장소에는 `/setup-matt-pocock-skills` 설정이 없다. Standards 축의 기준 문서는 [AGENTS.md](../../../AGENTS.md), [.agents/rules/README.md](../../rules/README.md), `docs/guides/`를 쓰고, Spec 축의 spec은 지시자의 요청·이슈·`handoffs/<작업>/plan.md`·`TODO.md`에서 찾는다.
- **PR 작성**: 본문 템플릿은 [pr](../pr/SKILL.md), GitHub 조작 우선순위는 [github-control](../github-control/SKILL.md)를 따른다.
