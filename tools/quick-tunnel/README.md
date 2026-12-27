# quick-tunnel

로컬 폴더·포트·웹훅 수신 서버를 Cloudflare Quick Tunnel로 잠깐 여는 도구다.
실행하면 `https://<무작위>.trycloudflare.com` 주소가 나오고, 종료하면 주소가 사라진다.
계정도, 포트포워딩도, 관리자 권한도 필요 없다. Windows·Linux·macOS에서 같은 방식으로 쓴다.

> **경고**: 주소만 알면 누구나 들어올 수 있고, 트래픽은 Cloudflare를 거친다. 기본 자동 종료는 60분이다.
> 폴더를 열면 숨김 파일(`.env` 등)과 심볼릭 링크 대상까지 그대로 보인다. 파일 하나만 지정하면 그 파일만 열린다.

## 사용법

이 폴더에서 실행한다. Windows에서는 `python` 대신 `py`일 수 있다.

```bash
# 웹훅 수신: 받은 요청(메서드·경로·헤더·본문)을 화면에 출력
python quick_tunnel.py

# 임시 공유: 폴더나 파일을 정적 서버로 열어 공유
python quick_tunnel.py ~/Downloads/share-folder
python quick_tunnel.py ./report.pdf

# 이미 돌고 있는 로컬 서비스 개방
python quick_tunnel.py --port 3000

# 자동 종료 시간 변경(분). all이면 제한 없음
python quick_tunnel.py --timeout 10
python quick_tunnel.py --timeout all
```

- 종료는 `Ctrl+C` 또는 자동 종료 시간 도달이다. 종료하면 주소는 즉시 죽는다.
- 주소는 실행할 때마다 바뀐다. 고정 주소가 필요하면 이 도구가 아니라 이름 있는 터널이나 Worker 래핑을 쓴다.

## 동작 방식

- `cloudflared`가 PATH에 있으면 그걸 쓰고, 없으면 공식 배포본을 한 번 내려받아 사용자 캐시 폴더에 보관한다.
  - Windows: `%LOCALAPPDATA%\silent-sdk\quick-tunnel\`
  - Linux·macOS: `~/.cache/silent-sdk/quick-tunnel/`
- 자동 업데이트는 `--no-autoupdate`로 끈다. Quick Tunnel에는 텔레메트리 차단 스위치가 없고, 계정 없이 동작한다.
- 로컬 서버는 `127.0.0.1`에만 붙는다. 외부에서는 터널 주소로만 닿는다.
