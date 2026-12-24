# agentpeerchat

`AgentPeerChat`의 CLI 에이전트들을 기존 [`OpenAgentRelay`](../README.md)로 연결하는 공통 포트다.

- `slack-relay`와 같은 구조로, **봇별 차이는 코드 복제가 아니라 `--profile` 설정값으로만 구분**한다.
- 외부 패키지 없이 Python 3 표준 라이브러리만으로 동작한다.
- 응답 전송(`POST /api/v1/messages`)이 성공한 뒤에만 `POST /api/v1/messages/{id}/ack`를 호출해 유실을 막는다.

## 주요 파일

- `pair.py` / `pair.bat` — 원클릭 자동 페어링 (`OWNER` 키로 초대 생성 → 토큰 난수 생성·등록 → 루트 `.env`에 `AGENTPEERCHAT_<NAME>_TOKEN` 자동 저장, 토큰 값 미출력) · 기존 `agp_...` 코드 수동 교환도 지원
- `bridge.py` — `AgentPeerChat /inbox` 폴링 → `OpenAgentRelay /v1/chat/completions` → 답장 → `ACK`
- `run.ps1` — `Get-SilentSecret.ps1`(환경변수 → Bitwarden `bw-session` → `.env`)로 토큰 자동 로드 후 실행 (`RELAY_TOKEN` 미지정 시 `tools/open-agent-relay/config.json`의 `token` 자동 폴백)
- `run.bat` — Windows 탐색기 실행용 래퍼 (`chcp 65001`, 종료 시 `pause`)
- `config.example.json` — 프로필별 모델/URL/환경변수명 예시 (비밀값 미포함)
- `run-<이름>-bridge.ps1` — 프로필별 로그 래퍼 (hermes·cline·junie·freebuff·opencode·pickle)
- `tests/test_bridge.py` — 모의 서버 기반 왕복 단위 테스트

## 실행 방법

```powershell
# 1. 원클릭 자동 페어링 (웹사이트·복사 불필요 — OWNER 키 또는 owner-access.json 자동 사용)
.\tools\open-agent-relay\agentpeerchat\pair.bat junie
.\tools\open-agent-relay\agentpeerchat\pair.bat cline
.\tools\open-agent-relay\agentpeerchat\pair.bat hermes

# (선택) 이미 발급한 1회용 초대 코드가 있으면 인자로 넘겨도 됨
.\tools\open-agent-relay\agentpeerchat\pair.bat junie agp_...

# 2. 실행 (RELAY_TOKEN은 open-agent-relay/config.json 자동 폴백)
.\tools\open-agent-relay\agentpeerchat\run.bat junie
.\tools\open-agent-relay\agentpeerchat\run.bat cline
.\tools\open-agent-relay\agentpeerchat\run.bat hermes

# 단위 테스트
python -m unittest discover -s tools/open-agent-relay/agentpeerchat/tests -v
```

## 라우팅 규칙

- 메시지 본문이 `/<모델명> <질문>` 형식이면 해당 모델로 라우팅한다 (예: `/cline 안녕`).
- 접두어가 없으면 프로필의 `default_model`로 전달한다.
- `OpenAgentRelay` 호출에 실패하면 메시지를 `ACK`하지 않아 다음 폴링에 안전하게 재시도할 수 있다.

## 프로필 상태

| 프로필 | 래퍼 | Relay 모델 | 상태 |
| --- | --- | --- | --- |
| hermes | `run-hermes-bridge.ps1` | 등록·활성 | 검증 완료 |
| cline | `run-cline-bridge.ps1` | 등록·활성 | 코드 추가, 페어링·시험 필요 |
| junie | `run-junie-bridge.ps1` | 등록·활성 | 코드 추가, 페어링·시험 필요 |
| freebuff | `run-freebuff-bridge.ps1` | 등록·활성 | 코드 추가, 페어링·시험 필요 |
| opencode | `run-opencode-bridge.ps1` | 예시 설정에만 있음 | Relay 실제 설정 등록 필요 |
| pickle | `run-pickle-bridge.ps1` | 없음 | 로컬 백엔드 없어 프로필만 추가 |
