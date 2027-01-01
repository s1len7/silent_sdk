---
description: metadata 표준을 포함한 새 스킬(SKILL.md) 기본 템플릿을 생성한다
---

# `/new-skill`

새 스킬(`/new-skill <스킬-이름>`)을 [.agents/skills/skill-creator/SKILL.md](../../../.agents/skills/skill-creator/SKILL.md) 절차에 따라 만든다.

1. **사전 확인**: 이름 인자가 없으면 먼저 묻고, `.agents/skills/`에서 중복 여부를 검색한다. 이미 있으면 덮어쓰지 않고 개선/신규 여부를 묻는다.
2. **위치**: `.agents/skills/<스킬-이름>/SKILL.md` (`name`은 폴더명과 동일, 영문 소문자·숫자·하이픈).
3. **기본 템플릿**:

```yaml
---
name: <스킬-이름>
description: <언제 쓰는지 좁고 구체적으로 1줄>
metadata:
  author: silent
  origin: custom # custom | adapted | external (adapted/external은 source URL 추가)
---

# `<스킬-이름>`

<한 줄 요약>

## 실행 순서

1. ...
```

4. `python3 tools/list-skills/list_skills.py --write`로 `.agents/skills/README.md`를 다시 생성하고 `check-dir-readme.sh` · `check-references.sh` · `check-links.sh`를 확인한다.
