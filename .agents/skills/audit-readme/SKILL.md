---
name: audit-readme
description: 장비 README의 형식과 타 장비 문서와의 일치를 대조한다 (`/audit-readme`).
metadata:
  author: silent
  origin: custom
---

# `/audit-readme`

장비별 README가 정해진 형식을 지키고 다른 장비 문서와 어긋나지 않는지 대조한다. 읽기 전용이다.

1. 대상: `devices/*/README.md` 전체와 루트 README의 장비 목록이다.
2. 섹션 순서·제목, 설치 명령 경로, 기능 목록이 실제 스크립트와 맞는지 확인한다.
3. 한 장비에서 고친 문제가 다른 장비에도 있는지 함께 찾는다.
4. 보고 형식: 장비별로 어긋난 항목만 나열한다. 수정은 승인 후에만 한다.
