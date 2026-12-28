# Security Policy

## Reporting a Vulnerability

보안 취약점, 토큰·비밀값 노출, 권한 우회 문제를 발견하면 **공개 이슈(Public Issue)로 올리지 말고** 아래 경로로 비공개 제보해 주세요.

- **GitHub Security Advisories**: 이 저장소의 **Security → Report a vulnerability** 사용

## Secret Handling

- 실제 토큰, API 키, 비밀번호, 실 도메인·URL·개인 경로는 저장소에 커밋하지 않습니다.
- 실수로 비밀값이 포함된 커밋을 발견하면 즉시 해당 키를 폐기·재발급(rotate)한 뒤 정리합니다.
