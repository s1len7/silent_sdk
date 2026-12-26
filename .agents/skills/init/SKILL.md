---
name: init
description: "silent_sdk 하위 폴더를 초기화(/init)할 때 사용한다. README.md, 필요 시 AGENTS.md·.gitkeep·.gitignore(config-hygiene 연계)를 생성하고 check-dir-readme/check-references로 검증한다."
---

# 하위 폴더 초기화 (`/init`)

`silent_sdk` 안에 새 하위 폴더를 만들거나 기존 하위 폴더의 기본 구조를 갖출 때 쓰는 절차다.
(`.gitattributes`·`.githooks`는 루트 저장소 전용이므로 하위 폴더 초기화에서는 다루지 않는다.)

## 필수 절차

1. **`README.md` 생성 (필수)**
   - 폴더 한 줄 요약, 주요 파일/역할 표, 사용법 또는 주의사항을 짧게 적는다.
2. **`AGENTS.md` 생성 (조건부)**
   - 이 폴더만의 고유 역할·실행 제약·예외 규칙이 있을 때만 생성한다.
   - 루트 `AGENTS.md`나 상위 규칙과 똑같은 내용은 복붙하지 않는다.
3. **`.gitkeep` 생성 (조건부)**
   - 폴더가 비어 있거나, git에서 제외되는 런타임 파일만 놓이는 폴더일 때 생성한다.
4. **`.gitignore` 생성 (조건부 · `config-hygiene` 연계)**
   - `config.json`, `state.json`, `*.log`, 토큰 등 git에 올리면 안 되는 파일이 생기면 같은 커밋에서 `.gitignore`에 등록한다.
   - 예시 설정 파일은 `*.example.*`에 placeholder만 넣는다 ([config-hygiene 스킬](../config-hygiene/SKILL.md) 준수).
5. **기계적 검증 (커밋 전 필수)**
   ```sh
   sh .githooks/check-dir-readme.sh
   sh .githooks/check-references.sh
   # 설정·상태 파일이 있을 때
   git check-ignore -v <런타임-파일>
   sh .githooks/check-example-secrets.sh <예시-파일>
   ```
6. **상위 목차 반영**
   - `tools/<새도구>`·`docs/<새문서>` 등 목록이 있는 상위 `README.md`에 1줄 추가한다.
