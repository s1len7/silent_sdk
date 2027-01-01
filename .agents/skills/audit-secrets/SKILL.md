---
name: audit-secrets
description: 공개 파일에 비밀값·개인정보가 노출됐는지 감사한다 (`/audit-secrets`).
metadata:
  author: silent
  origin: custom
---

# `/audit-secrets`

공개 저장소와 로그에 비밀값·개인정보가 들어갔는지 감사한다. 읽기 전용이며, 찾은 값 자체는 보고에 적지 않는다.

1. 대상: 추적 중인 파일 전체, `*.example.*` 예시 파일, README, 최근 커밋 diff이다.
2. 실제 도메인·URL·이메일·로컬 사용자 경로·Discord 숫자 ID·토큰·키 형태 문자열을 찾는다. 예시 파일은 `example.com`과 `<placeholder>`만 허용한다.
3. 찾으면 파일과 줄, 종류만 보고한다. 값은 가리고, 커밋 이력에 들어갔는지 함께 확인한다.
4. 수정과 이력 재작성은 승인 후에만 한다.
