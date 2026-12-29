# channel-purge

채팅 채널 메시지를 안전하게 비우는 CLI 도구 모음입니다.
플랫폼별 삭제 제약(Discord `bulk-delete` vs Slack 스레드 재귀 삭제)이 달라 구현은 각 폴더에 분리하고, **CLI 규약만 통일**합니다.

- 공통 옵션: `--channel <ID>`, `--token-env <환경변수명>`, 기본 `dry-run`, `--apply` 지정 시 실제 삭제
- 토큰은 환경변수에서만 읽으며 로그·예외에 값을 남기지 않습니다.

| 플랫폼 | 경로 | 비고 |
| --- | --- | --- |
| Discord | [discord/purge_channel.py](discord/purge_channel.py) | 봇 토큰, 최근 13일 23시간 2~100건 `bulk-delete` (1건·오래된 글 개별 삭제) |
| Slack | [slack/purge_channel.py](slack/purge_channel.py) | 유저 토큰(`xoxp-`), 스레드 답글 선삭제 후 부모 삭제 |
