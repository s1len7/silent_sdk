---
name: ci-debug
description: silent_sdk CI 실패 분석·해결 절차 (`/ci`: 최근 실패 GitHub Actions 로그 핵심 원인 요약, ci-debug: static-checks PSScriptAnalyzer·BOM·ASCII·baseline 원샷 해결).
metadata:
  author: silent
  origin: custom
---

> 작성일: 2026-12-25 · 갱신일: 2027-01-03 · 기준 도구: GitHub CLI gh 2.102.0, GitHub Actions, PSScriptAnalyzer 1.25.0·Windows PowerShell 5.1(버전 미확인·환경 미설치) · 검증 환경: Linux 컨테이너(gh 2.102.0 확인), PowerShell 미실행

# `ci-debug`

`silent_sdk`의 `static-checks` 또는 `version-tag` CI가 실패했을 때 따른다.

## `/ci` — 실패 로그 핵심 원인 요약

[github-control 스킬](../github-control/SKILL.md) 우선순위와 이 스킬의 절차에 따라 실패한 워크플로 로그를 조회한다.

- 실패 run·job 이름, 실패 단계, 핵심 에러 **5줄 이내**, 이번 변경과의 관련 여부(`유관 / 무관`)를 보고한다.
- 승인 전에는 `.github/workflows/`나 코드를 임의로 수정하지 않는다.
- 푸시 직후 확인이면 해당 커밋의 워크플로가 끝날 때까지 기다렸다가 성공·실패를 구분해 보고한다. 실패가 이번 변경과 무관한 기존 실패인지 함께 밝힌다.

## 1. 실패 원인 분리

```bash
gh run list -R s1len7/silent_sdk --limit 3 --json headSha,name,conclusion,databaseId
gh run view <RUN_ID> -R s1len7/silent_sdk --log-failed | tail -n 60
```

| 구분 | 판정 기준 | 조치 |
| --- | --- | --- |
| **신규 오류** | 내 커밋이 건드린 파일에서 발생 | 즉시 수정 후 재푸시 |
| **기존 오류** | 내 커밋 이전부터 동일 실패 | 사용자에게 기존/신규 분리 보고 후 별도 `fix(ci)` 커밋으로 해결 |
| **Stale baseline** | `psscriptanalyzer-baseline.txt` 경고만 남음 | 해당 줄 제거 |

## 2. 자주 나는 패턴과 즉시 해법

- **`PSAvoidOverwritingBuiltInCmdlets` (`Write-Log`)**: PowerShell 기본 cmdlet과 이름이 겹친다. `Write-SetupLog`·`Write-BridgeLog` 등으로 함수명과 호출부를 모두 바꾼다(원래 UTF-8 BOM 여부 반드시 유지).
- **`PSReviewUnusedParameter`**: 중첩 함수 안에서 상위 매개변수를 참조하면 발생한다. `-Param $Param` 형태로 명시 전달한다.
- **비ASCII PowerShell 파일**: UTF-8 BOM(`\xef\xbb\xbf`) 없이 저장하면 Windows PowerShell 5.1에서 깨진다.
- **순수 ASCII 파일 (`lib-agent-rules.ps1` 등)**: 수정 후 비ASCII 바이트 `0`개인지 확인한다.
- **새 디렉터리 차단**: `README.md` 누락 여부를 `sh .githooks/check-dir-readme.sh`로 확인한다.
