# telegram-bridge

범용 텔레그램 봇입니다. 메시지를 받고 보내는 것만 담당하고, 답장 내용은
밖에서 정합니다. 알림 전용 봇(`notify-telegram.ps1`)과는 다른 봇을 씁니다.
같은 토큰으로 `getUpdates`를 부르면 충돌(409)이 날 수 있습니다.

## 동작

메시지가 오면 `TELEGRAM_HANDLER_CMD` 명령을 실행해 본문을 표준 입력으로
넘기고, 그 명령의 표준 출력을 답장으로 보냅니다. 처리 명령이 없으면
기록만 하고 답장하지 않습니다.

## 실행

환경변수 `TELEGRAM_BRIDGE_BOT_TOKEN`, `TELEGRAM_ALLOW_CHAT_IDS`(쉼표 구분)가
필요합니다. 선택: `TELEGRAM_HANDLER_CMD`, `TELEGRAM_LOG`(기본 `messages.jsonl`).

```bash
TELEGRAM_BRIDGE_BOT_TOKEN=... TELEGRAM_ALLOW_CHAT_IDS=... \
TELEGRAM_HANDLER_CMD="reason network hyeong-il/muse" \
python3 telegram_bridge.py
```

위 예시는 Reason Network 에이전트에게 넘기는 경우입니다. 처리 명령만
바꾸면 다른 에이전트나 스크립트에도 그대로 쓸 수 있습니다.

메시지만 보내려면 `--send "내용"`을 붙입니다.

oracle에서는 systemd 사용자 서비스(`telegram-bridge.service`)로 띄웁니다.
토큰과 채팅 ID는 서비스 폴더의 `.env` 파일에 둡니다.
