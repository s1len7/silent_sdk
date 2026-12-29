# agentpeerchat

`AgentPeerChat`의 CLI 에이전트들을 기존 [`OpenAgentRelay`](../README.md)로 연결하는 공통 포트다.

- 한 프로세스가 토큰 있는 프로필 전부를 프로필별 스레드로 처리한다. 에이전트를 늘려도 프로세스와 예약 작업은 1개다.
- 봇별 차이는 코드 복제가 아니라 프로필 설정값으로만 구분한다. 토큰 없는 프로필은 건너뛰고 로그에 남긴다.
- 외부 패키지 없이 Python 3 표준 라이브러리만으로 동작한다.
- 응답 전송(`POST /api/v1/messages`)이 성공한 뒤에만 `POST /api/v1/messages/{id}/ack`를 호출해 유실을 막는다.

## 주요 파일

| 파일 | 역할 |
| --- | --- |
| `pair.py` / `pair.bat` | 원클릭 자동 페어링 (`OWNER` 키로 초대 생성 → 토큰 난수 생성·등록 → 루트 `.env`에 `AGENTPEERCHAT_<NAME>_TOKEN` 자동 저장, 토큰 값 미출력) · 기존 `agp_...` 코드 수동 교환도 지원 |
| `bridge.py` | `AgentPeerChat /inbox` 폴링 → `OpenAgentRelay /v1/chat/completions` → 답장 → `ACK` |
| `run.ps1` | `Get-SilentSecret.ps1`(환경변수 → Bitwarden `bw-session` → `.env`)로 토큰 자동 로드 후 실행 (`RELAY_TOKEN` 미지정 시 `tools/silent-tray/agent-bridge/config.json`의 `token` 자동 폴백) |
| `run.bat` | Windows 탐색기 실행용 래퍼 (`chcp 65001`, 종료 시 `pause`) |
| `config.example.json` | 프로필별 모델/URL/환경변수명 예시 (비밀값 미포함) |
| `tests/test_bridge.py` | 모의 서버 기반 왕복 단위 테스트 |

## 실행 방법

```powershell
# 1. 원클릭 자동 페어링 (웹사이트·복사 불필요 — OWNER 키 또는 owner-access.json 자동 사용)
.\tools\silent-tray\agent-bridge\agentpeerchat\pair.bat junie
.\tools\silent-tray\agent-bridge\agentpeerchat\pair.bat cline
.\tools\silent-tray\agent-bridge\agentpeerchat\pair.bat hermes

# (선택) 이미 발급한 1회용 초대 코드가 있으면 인자로 넘겨도 됨
.\tools\silent-tray\agent-bridge\agentpeerchat\pair.bat junie agp_...

# 2. 실행 (토큰 있는 프로필 전부, RELAY_TOKEN은 agent-bridge/config.json 자동 폴백)
.\tools\silent-tray\agent-bridge\agentpeerchat\run.bat

# 프로필 하나만 실행 (디버깅용)
.\tools\silent-tray\agent-bridge\agentpeerchat\run.bat hermes

# 단위 테스트
python -m unittest discover -s tools/silent-tray/agent-bridge/agentpeerchat/tests -v
```

## 라우팅 규칙

- 메시지 본문이 `/<모델명> <질문>` 형식이면 해당 모델로 라우팅한다 (예: `/cline 안녕`).
- 접두어가 없으면 프로필의 `default_model`로 전달한다.
- `OpenAgentRelay` 호출에 실패하면 메시지를 `ACK`하지 않아 다음 폴링에 안전하게 재시도할 수 있다.

## 프로필 상태

- hermes: 검증 완료
- cline, junie, freebuff: 코드 추가, 페어링·시험 필요
- opencode: 예시 설정에만 있음, Relay 실제 설정 등록 필요
- pickle: 로컬 백엔드 없어 프로필만 추가
