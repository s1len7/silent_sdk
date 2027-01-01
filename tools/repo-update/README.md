# repo-update

로컬 변경과 충돌 없이 저장소를 `origin/main`으로 최신화하는 실행기다.

## 주요 파일

- `update-repo.bat` — 더블클릭 실행용 래퍼 (UTF-8, 종료 시 `pause`)
- `update-repo.ps1` — `git fetch` → 무충돌 시 `ff-only` / 자동 `rebase`, 충돌 시 안전한 복구 선택지 제공

> 실행 중인 자기 폴더 잠금을 피하기 위해 `%TEMP%` 복사 실행 로직을 포함한다(`%TEMP%\repo-update.ps1`).
