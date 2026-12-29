# slack channel purge

Slack 채널 메시지(스레드 답글 포함)를 안전하게 삭제하는 도구입니다.
유저 토큰(`xoxp-`)을 환경변수로 읽으며 기본값은 `dry-run`입니다.

```bash
export SLACK_USER_TOKEN="xoxp-..."
python3 purge_channel.py --channel C0123456789
python3 purge_channel.py --channel C0123456789 --apply
```
