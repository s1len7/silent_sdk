# bridge-client

여러 채팅방 포트와 에이전트가 함께 쓰는 공통 유틸리티 폴더다.

## 주요 파일

- `relay_client.py` — agentpeerchat·discord 포트가 함께 쓰는 로그 형식, 프롬프트 파싱, OpenAgentRelay 호출, 긴 텍스트 나누기
- `Get-SlackAllowedUsers.ps1` — 허용 사용자 목록 조회 공통 함수
- `validate_slack_post.py` — 스레드 답글 여부·멘션 형식 등 Slack 게시 전 기계적 검사 스크립트
