# CI/CD 개념 정리 치트시트

CI/CD는 **코드 변경이 버그 없이 자동으로 검사(CI)되고, 안전하게 배포(CD)되게 만드는 파이프라인**이다.

## 1. 한눈 흐름도

```mermaid
flowchart LR
    A[코드 수정] --> B[git push]
    subgraph CI["CI (자동 검증)"]
        direction LR
        C[정적 검사/린트] --> D[테스트] --> E[보안 스캔]
    end
    B --> CI
    CI -->|실패| F[원인 수정 후 재푸시]
    F --> B
    CI -->|통과| G{배포 방식}
    subgraph CD["CD (자동 전달/배포)"]
        direction LR
        H[빌드/릴리즈] --> I[장비 반영/재시작]
    end
    G -->|Continuous Delivery| J[사람 승인 후 배포]
    G -->|Continuous Deployment| CD
    J --> I
```

## 2. CI vs CD 차이

| 구분 | 뜻 | 하는 일 | 목표 |
| --- | --- | --- | --- |
| **CI** (Continuous Integration) | 지속적 통합 | `push`/PR마다 자동 린트·테스트·보안 검사 | 깨진 코드가 `main`에 안 섞이게 막기 |
| **CD** (Continuous Delivery) | 지속적 전달 | 빌드·패키징까지 자동, **운영 반영은 사람 승인** | 언제든 바로 배포 가능한 상태 유지 |
| **CD** (Continuous Deployment) | 지속적 배포 | CI 통과 시 **사람 승인 없이 바로 운영 반영** | 수동 배포·재시작 실수 제거 |

## 3. `silent_sdk` 현재 상태

| 단계 | 상태 | 실제 구성 |
| --- | --- | --- |
| **로컬 사전 검사** | 적용됨 | `.githooks/pre-commit` (깨진 문자, BOM, 헤드리스, `silent-log`, `llms.txt`) |
| **CI** | 적용됨 | GitHub Actions: `static-checks` · `security` · `codeql` · `lychee` · `silent-sdk-bot` · `version-tag` · `dependabot-auto-merge` · `pages build and deployment` ([워크플로별 정리](../../config/bots.md)) |
| **CD** | 보류 중 | 현재는 `desktop`에서 수동 또는 `remote-mcp` `git_pull`로 반영 (추후 Self-hosted Runner 검토) |

## 4. 도입 시 핵심 원칙 3가지

1. **CI 통과 전 배포 금지**: `workflow_run` 등으로 `static-checks`·`security` `success`일 때만 CD 실행
2. **외부 포트 노출 최소화**: 개인 PC 배포는 GitHub Self-hosted Runner처럼 내부에서 끌어오는 방식 우선
3. **되돌리기(Rollback) 경로 확보**: 실패 시 직전 커밋으로 바로 복구 가능하게 버전 태그(`CalVer`) 유지
