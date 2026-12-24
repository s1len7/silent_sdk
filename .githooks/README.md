# .githooks

커밋 전 로컬 자동 검사 훅과 보조 스크립트를 두는 폴더다.

## 주요 파일

| 파일 | 역할 |
| --- | --- |
| `pre-commit` | 한글 깨짐, BOM, 백업 파일, PSScriptAnalyzer, ShellCheck, 헤드리스 실행, 안전 보고, 새 폴더 `README.md` 누락 등 일괄 검사 |
| `check-headless.sh` | 콘솔 창을 띄우는 실행 패턴 차단 |
| `check-dir-readme.sh` | 새로 추가된 디렉터리에 `README.md`가 없으면 커밋 차단 |
| `check-shellcheck.sh` / `check-psscriptanalyzer.ps1` / `check-safety-report.sh` / `check-setup-registration.sh` |  |
