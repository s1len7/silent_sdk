---
name: audit-telemetry
description: 설치 모듈의 텔레메트리·광고 차단 설정이 빠졌는지 점검한다 (`/audit-telemetry`).
metadata:
  author: silent
  origin: custom
---

# `/audit-telemetry`

설치 스크립트 전부에 텔레메트리·분석·데이터 제공·학습·광고 차단 OFF 설정이 있는지 점검한다. 읽기 전용이다.

1. 대상: `devices/*/scripts/setup-*.ps1`, `setup-*.sh` 전체이다.
2. 스크립트마다 차단 설정이 있는지, 불가능하면 `# Telemetry:` 또는 `# Ads:` 확인 사유가 적혀 있는지 본다.
3. 빠진 스크립트는 장비와 파일명을 붙여 나열한다. 설정값이 실제 프로그램 기본값과 어긋나는지도 함께 본다.
4. 수정은 승인 후에만 한다.
