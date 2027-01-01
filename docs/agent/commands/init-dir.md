---
description: silent_sdk 하위 폴더를 초기화한다 (README.md, 조건부 AGENTS.md/.gitkeep/.gitignore, 훅 검증)
---

# `/init-dir`

대상 하위 폴더(`/init-dir <하위-폴더-경로>`)를 [.agents/skills/init-dir/SKILL.md](../../../.agents/skills/init-dir/SKILL.md) 절차에 따라 초기화한다.

0. **사전 가드**: 경로 인자가 없으면 먼저 묻고, 대상이 저장소 루트(`git rev-parse --show-toplevel`)면 즉시 중단하며, 기존 `README.md`·`AGENTS.md`·`.gitignore`는 덮어쓰지 않는다.
1. `README.md` 생성 (필수: 한 줄 요약 + 파일 표)
2. `AGENTS.md` 생성 (해당 폴더 고유 규칙·제약이 있을 때만)
3. `.gitkeep` 생성 (빈 폴더 또는 런타임 전용 폴더일 때)
4. `.gitignore` 생성 (git 제외 대상이 있을 때, `config-hygiene` 스킬 연계)
5. `check-dir-readme.sh` · `check-references.sh` · (필요 시) `git check-ignore` / `check-example-secrets.sh` 확인
6. 상위 `README.md` 목차에 1줄 연결
