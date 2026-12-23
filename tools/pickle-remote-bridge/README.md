# pickle-remote-bridge (`HTTPS 443` 화이트리스트 원격 실행 브리지)

SSH 클라이언트(`ssh`/`scp`/`paramiko`)가 없는 격리 환경(`Pickle` 등)에서, **허용 포트 `443`(HTTPS)** 만으로 원격 장비의 **사전 허용된 명령(`actions`)** 만 안전하게 실행하기 위한 경량 브리지다.

## 보안 원칙

- **Fail-closed**: `REMOTE_BRIDGE_TOKEN` 환경변수가 비어 있으면 서버가 기동하지 않는다.
- **임의 명령 실행 불가**: `shell=False` 고정, 요청 본문의 `action`이 `config.json`에 등록돼 있지 않으면 즉시 `403` 거부.
- **로컬 바인딩**: 서버 자체는 `127.0.0.1:8790`에만 붙이고, 외부는 **Synology DSM 리버스 프록시 / Caddy / Cloudflare Tunnel** 등 `HTTPS 443`으로 감싼다.
- **감사 로그**: 실행·거부·타임아웃 이력을 `audit.jsonl`에 남긴다 (토큰 원문은 기록하지 않음).

## 실행 (원격 PC / NAS)

Windows(`run.ps1`)는 공용 `tools/bw-session/Get-SilentSecret.ps1`로 **`환경변수 → Bitwarden CLI(bw-session) → 저장소 루트 .env`** 순서로 `REMOTE_BRIDGE_TOKEN`을 읽는다.

```bash
cd tools/pickle-remote-bridge
cp config.example.json config.json   # 필요한 allowlist action만 등록 (.gitignore 권장)
export REMOTE_BRIDGE_TOKEN="충분히-긴-랜덤-토큰"
python3 server.py
```

## 호출 예시 (`Pickle` 등 클라이언트)

```bash
curl -fsS https://<도메인>/health
curl -fsS -X POST https://<도메인>/run \
  -H "Authorization: Bearer $REMOTE_BRIDGE_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"action":"status"}'
```

## 테스트

```bash
python3 -m unittest discover -s tools/pickle-remote-bridge -p 'test_*.py'
```
