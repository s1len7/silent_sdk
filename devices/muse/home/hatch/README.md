# hatch

Muse VM 홈 디렉터리 백업이자, 다른 로컬 CLI 에이전트도 복사해 쓸 수 있는 **상시 프롬프트·메모리 템플릿(`*.template.md`)** 자리입니다.
실제 사용 파일(`MEMORY.md`, `USER.md`, `SOUL.md`, `IDENTITY.md`, `TOOLS.md`, `HEARTBEAT.md`, `PROACTIVE_PREFERENCES.md`)은 `.gitignore`로 커밋에서 제외됩니다.

## 사용법

1. 필요한 `*.template.md`를 같은 폴더(또는 각 로컬 에이전트 홈 디렉터리)에 `.template`을 뗀 이름으로 복사한다.
2. `<placeholder>`를 실제 환경·선호에 맞게 채운다 (**비밀값·토큰·PII 입력 금지**).
3. `AGENTS.md`는 저장소 루트 [AGENTS.md](../../../../AGENTS.md)를 그대로 쓰거나 동기화한다.

## 템플릿 목록

| 템플릿 | 복사 대상 (gitignore) | 역할 |
| --- | --- | --- |
| [MEMORY.template.md](MEMORY.template.md) | `MEMORY.md` | 오래 남을 사실·결정·진행 상태 (작업 로그와 분리) |
| [USER.template.md](USER.template.md) | `USER.md` | 호칭·말투·작업 경계·비용/토큰 선호 |
| [SOUL.template.md](SOUL.template.md) | `SOUL.md` | 페르소나·보고 태도·외부 입력 경계 |
| [IDENTITY.template.md](IDENTITY.template.md) | `IDENTITY.md` | 에이전트 이름·직책·실행 환경·멘션 ID |
| [TOOLS.template.md](TOOLS.template.md) | `TOOLS.md` | 장비별 경로·자주 쓰는 명령·확인된 함정 (토큰 절약) |
| [HEARTBEAT.template.md](HEARTBEAT.template.md) | `HEARTBEAT.md` | 정기 점검 주기·대상·조용히 통과 조건 |
| [PROACTIVE_PREFERENCES.template.md](PROACTIVE_PREFERENCES.template.md) | `PROACTIVE_PREFERENCES.md` | 능동 메시지 허용 시간대·금지 항목 |

> 참고: `check-private-files.sh`는 현재 `MEMORY.md`·`USER.md`만 경로 무관 강제 차단한다. 나머지 5종은 이 폴더의 `.gitignore`로 차단된다.
