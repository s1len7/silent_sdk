# slack-common

여러 Slack 브리지와 에이전트가 함께 쓰는 공통 유틸리티 폴더다.

## 주요 파일

- `Get-SlackAllowedUsers.ps1` — 허용 사용자 목록 조회 공통 함수
- `validate_slack_post.py` — 스레드 답글 여부·멘션 형식 등 Slack 게시 전 기계적 검사 스크립트

관련 도구: [slack-relay](../slack-relay/README.md) · [slack-hermes](../slack-hermes/README.md) · [slack-duckchat](../slack-duckchat/README.md) · [slack-devin](../slack-devin/README.md)
