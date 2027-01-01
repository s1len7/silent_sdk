# home-assistant (위젯 창)

공용 싱글톤 웹 위젯 실행기([`../platform-windows/open-web-widget.ps1`](../platform-windows/open-web-widget.ps1))로 Home Assistant 대시보드를 세로 폰 해상도(`390×844` 기본값, 1번 메인모니터 정중앙)의 Chrome 앱 창(`--app=`)으로 연다.

## 실행 방법

```powershell
# URL 직접 지정 (기본 390x844 세로 위젯)
.\open-ha-widget.ps1 -Url 'https://ha.example.com/lovelace/0'

# 크기 지정
.\open-ha-widget.ps1 -Url 'https://ha.example.com/lovelace/0' -Width 390 -Height 844

# 설정 파일(homeAssistant.url) 또는 환경변수 HOME_ASSISTANT_URL 사용
.\open-ha-widget.ps1 -ConfigPath '..\tray-config.json'
```

- 더블클릭 실행은 `open-ha-widget.bat`을 사용한다.
- 이미 `Home Assistant` 제목의 위젯 창이 열려 있으면 새 창을 띄우지 않고 기존 창으로 포커스를 옮긴다.
