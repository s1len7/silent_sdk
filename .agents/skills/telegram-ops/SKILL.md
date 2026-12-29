---
name: telegram-ops
description: tools/silent-tray/agent-bridge/telegram와 장비별 알림 스크립트로 텔레그램 메시지 전송·수정·청소·고정·리액션·파일 전송·명령 메뉴를 다룰 때
metadata:
  author: silent
  origin: custom
---

# `telegram-ops`

공용 단일 소스 [`tools/silent-tray/agent-bridge/telegram/telegram_bridge.py`](../../../tools/silent-tray/agent-bridge/telegram/README.md) 및 장비별 송신 스크립트 운영 절차다. (규칙 정본: [verification-and-security.md §5](../../rules/verification-and-security.md#5-비밀값-로드-표준-및-단일-폴러-원칙))

## 1. 사전 경계·자격 증명

- **단일 폴러**: 인자 없는 폴링(`getUpdates`)은 `silent-oracle-1`의 `telegram-bridge.service` **1곳**에서만 실행한다.
- **`OpenClaw` 분리**: 자체 게이트웨이가 봇을 직접 점유하므로 별도 봇 토큰으로 유지한다.
- **자격 증명 순서**: ① Bitwarden(`TELEGRAM_BOT_TOKEN` · `TELEGRAM_CHAT_ID` · `TELEGRAM_ALLOW_CHAT_IDS`) → ② `.env` → ③ OS env. 토큰·채팅 ID는 출력하지 않는다.
  - `silent-oracle-1`은 무인 장비라 볼트 키 대신 권한 `600` 파일 `~/.telegram-notify`를 사용한다.
  - 장비 스크립트 폴백 경로는 OS 환경변수를 읽지 않으므로 `.env`가 없으면 Bitwarden이 필요하다.

## 2. 장비별 전송 (송신 전용)

메시지 형식은 **`[장비][에이전트] 내용`**으로 통일한다 (`telegram_bridge.py --send`는 4,096자 초과 시 줄바꿈 경계 기준으로 자동 분할 전송하며, `edit`은 단일 메시지 한도인 4,096자에서 잘린다).

| 장비 | 명령 |
| --- | --- |
| `desktop` (Windows) | `powershell -NoProfile -File devices\desktop\scripts\notify-telegram.ps1 -Text "내용" -Agent <에이전트명>` |
| `silent-oracle-1` (Linux) | `python3 ~/silent_sdk/tools/silent-tray/agent-bridge/telegram/telegram_bridge.py --send "[silent-oracle-1][<에이전트명>] 내용" --env-file ~/.telegram-notify` |
| 기타 Linux | `bash devices/generic-ubuntu/scripts/notify_telegram.sh "내용" <에이전트명>` |
| `imac-27-2019` (macOS) | `bash devices/imac-27-2019/scripts/notify_telegram.sh "내용" <에이전트명>` |

- `desktop`·`generic`·`imac` 스크립트는 `[장비][에이전트]` 접두사를 자동 부여한다. `Oracle` 직접 호출은 본문에 직접 넣는다.
- **종료 코드 차이**: `desktop`·`generic` 스크립트는 전송 실패 시 경고만 남기고 `0`을 반환한다. `telegram_bridge.py` 직접 호출은 `1`을 반환하므로 호출자가 전체 작업 실패로 오인하지 않게 처리한다.
- **`--sent-log` 기본값**: `tools/silent-tray/agent-bridge/telegram/state/sent.jsonl`. 실행 폴더에 만들지 않는다.
- **시험 전송 주의**: 시험 전송 전에는 착수 보고를 먼저 한다.

## 3. 공용 브리지 주요 명령 (순수 stdlib, 실행 시 0토큰)

| 명령 | 용도 |
| --- | --- |
| `--send "내용" [--silent] [--reply-to ID]` | 텍스트 전송 (`sent.jsonl`에 `message_id` 기록) |
| `--edit ID "새 내용"` | 기존 메시지 수정(상태판 덮어쓰기) |
| `--delete ID` / `--cleanup` | 48시간 이내 단건 삭제 / `sent.jsonl` 100개 단위 일괄 삭제 |
| `--pin ID [--silent]` / `--unpin ID\|all` | 메시지 고정 / 해제 |
| `--react ID "👀"` | 이모지 리액션(빈 문자열 해제) |
| `--typing [ACTION]` | 상단 활동 표시(`sendChatAction`) |
| `--file PATH` / `--photo PATH` | 파일·사진 전송 (`--caption` 선택) |
| `--commands "cmd:desc,..."` | `/` 메뉴 명령 등록(JSON 파일 지원) |

공통 옵션: `--chat-id ID`, `--env-file PATH`, `--sent-log PATH`.

## 4. 한계 (방 청소)

- 텔레그램 Bot API는 히스토리 조회 API가 없고 48시간 초과 메시지는 삭제할 수 없다.
- `--cleanup`은 `sent.jsonl`에 기록된 최근 48시간 이내 메시지만 삭제한다. 이미 쌓인 옛 메시지는 앱에서 기록 삭제로 정리한다.
