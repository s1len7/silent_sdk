---
name: wizard
description: 사람만 할 수 있는 수동 절차(자격증명·CI 비밀값·외부 대시보드·마이그레이션)를 단계별 대화형 bash 마법사로 만들 때 쓴다. template.sh 기반으로 단계만 채운다.
license: MIT
metadata:
  author: mattpocock
  origin: external
  source: https://github.com/mattpocock/skills
---

# wizard

이 스킬은 [mattpocock/skills](https://github.com/mattpocock/skills)의 `skills/engineering/wizard/` 경로를 커밋 `558baad362af1352fb24c7998d758ba15ed8d581`(2026-12-28, v1.3.2)에서 **수정 없이** 가져온 외부 스킬이다(MIT). 출처·검토 내역은 [UPSTREAM.md](UPSTREAM.md), 라이선스 원문은 [LICENSE](LICENSE)에 있다.

## 읽는 법

- **절차 원문**: [upstream/SKILL.md](upstream/SKILL.md)을 먼저 읽고 그대로 따른다. 원문은 영어다.
- **`SKILL_DIR` = `upstream/`**: 원문이 `SKILL_DIR/...`나 같은 폴더의 참고 파일을 가리키면 모두 `.agents/skills/wizard/upstream/` 아래 경로다.
- **원문을 고치지 않는다.** 빠진 점·충돌·버그를 발견하면 사용자에게 알리고 [UPSTREAM.md](UPSTREAM.md)에 기록만 남긴다.
- **충돌 시**: 원문과 저장소 규칙([AGENTS.md](../../../AGENTS.md), [.agents/rules](../../rules/README.md))이 다르면 저장소 규칙을 따르고 충돌을 보고한다.
- **플랫폼**: 원문 `template.sh`는 bash용이다. Windows desktop 셋업은 PowerShell 셋업 모듈(`devices/desktop/scripts/setup-*.ps1`)로 만들고, 마법사는 Linux·macOS·WSL에서만 쓴다.
- **원본 템플릿**: [upstream/template.sh](upstream/template.sh)를 복사해 단계만 채운다.
