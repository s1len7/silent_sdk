# hermes-headless

세션 0(SSH)에서 Hermes CLI를 실행할 때 쓰는 정리 래퍼다.

```powershell
powershell -File tools\hermes-headless\run-hermes-headless.ps1 -z '질문'
```

- 실행 전후 세션 0 게이트웨이를 대조해, 새로 생긴 것만 `hermes gateway stop`으로 정리한다.
- 정리 뒤에도 세션 0 게이트웨이가 남으면 오류로 끝낸다.
- GUI 앱 실행 요청은 이 래퍼가 아니라 사용자 세션에 창을 띄우는 것으로 처리한다.
