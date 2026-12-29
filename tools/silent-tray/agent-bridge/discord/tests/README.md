# tools/silent-tray/agent-bridge/discord/tests

`discord` 브리지 단위·모의 Gateway/REST 왕복 테스트를 두는 폴더다.
멘션·허용 목록·봇 에코 방지 판정, 2,000자 나누기, `429` 재시도,
첨부 multipart, 웹소켓 프레임 코덱, Identify·READY·resume·치명적 종료 코드를 확인한다.

```powershell
python -m unittest discover -s tools/silent-tray/agent-bridge/discord/tests -v
```
