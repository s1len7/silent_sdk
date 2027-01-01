# 채널 운영 자동화 (`tools/channel-ops`)

Discord 채널 운영(일일 백업 → 필요 시 아카이브 이름 변경 → 새 채널 생성 → `[공지]` 게시·고정)을 **0토큰**으로 수행하는 도구입니다.
LLM 호출 없이 Discord REST API만 사용하며, **기본은 드라이런**이고 `--apply` 없이는 채널을 바꾸지 않습니다.

- 삭제 API는 구현하지 않았다. 기존 채널과 메시지는 지우지 않고 아카이브 이름 변경으로 회전하는 설계다([messaging-ops `channel-ops`](../../.agents/skills/messaging-ops/references/channel-ops.md)).
- 회전 시 순서: 새 채널 생성 → 원래 채널을 `archive-YYYY-MM-<이름>`으로 이름 변경 → 새 채널에 `[공지]` 게시 후 고정.
- 같은 이름의 새 채널이 이미 있으면 새로 만들지 않는다(멱등). 아카이브 이름이 이미 쓰이면 중단하고 보고한다.

## 1. 구성 파일

| 경로 | 역할 |
| --- | --- |
| `tools/channel-ops/channel_ops.py` | 본체: 클라이언트, 백업, 회전 판단·실행, CLI |
| 로그 | 공용 `tools/silent-log/silent_log.py`를 import(벤더 사본 없음). 단독 실행 시 `Path(__file__).parents[1] / "silent-log"` 경로에서 찾고, 저장소 레이아웃이 없으면 조용히 다른 모듈을 쓰지 않고 실패한다 |
| `tools/channel-ops/register-task.ps1` | Windows 작업 스케줄러 등록(멱등, 기본 드라이런) |
| `tests/test_channel_ops.py` | 단위·엔드투엔드 테스트(로컬 HTTP 목 서버 사용, 외부 네트워크 없음) |

## 2. 준비

- Python 3.10 이상, 표준 라이브러리만 사용(패키지 설치 없음).
- Discord 봇 토큰: 환경변수 `DISCORD_BOT_TOKEN` 또는 `--token-file <경로>` 또는 `--env-file <.env 경로>`.
  - `.env` 예: `DISCORD_BOT_TOKEN=...` 한 줄(괄호 안 값은 실제 토큰으로 교체). `#` 주석은 무시되고, 이미 있는 환경변수가 우선한다.
  - 셸 히스토리·프로세스 목록에 남지 않도록 환경변수나 토큰 파일·`.env`를 쓰고, 파일 권한은 본인만 읽기(예: `600`)로 둔다.
- 봇 권한과 위치: 대상 길드에서 `Manage Channels`(이름 변경·생성), `Manage Messages`(공지 고정), `Read Message History`(메시지 읽기). 봇이 대상 길드에 있어야 한다.
- 기본 대상: 길드의 모든 텍스트 채널. 특정 채널만 보려면 `--channel`을 반복하거나 설정 파일의 `channels`를 쓴다.

### 설정 파일 예시 (`tmp/channel-ops.config.json`, git 미추적 권장)

```json
{
  "guild_id": "123456789012345678",
  "channels": ["hub-main", "ops-relay"],
  "max_messages": 200,
  "max_days": 7,
  "archive_dir": "tmp/channel-archive",
  "apply": false
}
```

- `apply: true`는 실제 변경을 허용한다. 스케줄러에서는 CLI `--apply`로 넘기는 편이 안전하다.
- 환경변수: `CHANNEL_OPS_GUILD_ID`, `CHANNEL_OPS_CHANNEL_IDS`(쉼표·공백 구분).

## 3. 사용법

```bash
# 1) 드라이런(기본): 읽기 + 로컬 백업만. 채널 변경 없음.
python3 tools/channel-ops/channel_ops.py --guild-id 123456789012345678

# 2) 특정 채널만, 백업 기준일을 오늘로
python3 tools/channel-ops/channel_ops.py \
  --guild-id 123456789012345678 \
  --channel hub-main --channel ops-relay \
  --since 2026-12-26

# 3) 실제 회전(생성→이름 변경→공지→고정)
python3 tools/channel-ops/channel_ops.py --guild-id 123456789012345678 --apply
```

| 옵션 | 의미 |
| --- | --- |
| `--apply` | 이름 변경·생성·게시·고정 허용(미지정 시 드라이런) |
| `--dry-run` | 드라이런 강제(`--apply`와 함께 쓰면 오류) |
| `--guild-id` | 길드 ID(환경변수·설정 파일 우선) |
| `--channel` (반복) | 채널 ID 또는 이름 |
| `--config` | JSON 설정 파일 |
| `--since YYYY-MM-DD` | 백업 기준 시각(해당일 00:00 KST 이후). 기본은 **전날 00:00 KST** |
| `--max-messages` | 회전 기준 메시지 수(기본 200, 초과 시 회전) |
| `--max-days` | 회전 기준 채널 경과 일수(기본 7, 이상 시 회전) |
| `--max-pages` | 백업 조회 페이지 상한(기본 200, 페이지당 100건 = 최대 2만 건) |
| `--archive-dir` | 백업 디렉터리(기본 `<저장소>/tmp/channel-archive`) |
| `--log-file` | 로그 파일(기본 `<저장소>/tmp/channel-ops/channel-ops.log`) |
| `--token-file` | 토큰 파일(환경변수가 있으면 우선) |
| `--env-file` | `KEY=VALUE` 파일을 설정·토큰 앞에 로드(이미 있는 환경변수 우선) |
| `--base-url` | API 기본 URL(로컬 목 서버·테스트용. 운영에서는 기본값 사용) |
| `--timeout`, `--max-retries` | HTTP 타임아웃(초), 429 재시도 횟수(기본 3) |
| `--min-level` | 로그 최소 수준(`debug`·`info`·`warn`·`error`) |

출력(요약)은 표준 출력, 로그는 표준 오류와 로그 파일로 나간다. 토큰·비밀값은 출력에 없다.

```
channel-ops 2026.12.26.0 mode=apply guild=1 channels=1 rotated=1 backup_only=0 planned=0 skipped_archived=0 failed=0
[general] id=100 messages=300 age_days=4377.0 action=ROTATED archive_id=100 new_channel_id=800001
  reason: created
NEW_CHANNEL_ID 800001
backup_dir=.../tmp/channel-archive run_at=... KST
```

- `NEW_CHANNEL_ID <id>` 줄이 새 채널 ID 보고용이다. 팀 보고·ID 고정 폴링 설정 갱신에 이 값을 쓴다.
- 종료 코드: `0` 정상(건너뜀 포함), `1` 일부 채널 실패, `2` 설정·인증·전제 오류.

## 4. 동작 방식

1. **조회**: 길드 채널 목록 → 대상 채널의 메시지를 최신부터 페이지네이션해 기준 시각 이후를 모은다(보관용).
2. **백업**: JSON+MD를 `tmp/channel-archive/YYYY-MM-DD-<채널명>.{json,md}`에 저장(드라이런에서도 로컬 백업은 쓴다).
3. **회전 판단**: 기준 이후 메시지 수가 200 초과 **또는** 채널 생성 후 7일 이상이면 회전.
   - 생성 시각은 Discord ID(스노우플레이크)에서 계산한다(채널 객체에 생성 시각이 없을 수 있음).
4. **실행(apply)**: 권한 덮어쓰기와 카테고리를 유지한 새 채널 생성 → 원래 채널 이름 변경 → `[공지]` 게시 → 고정.
5. **보고**: 요약과 새 채널 ID를 표준 출력으로 남기고, 로그 파일에 `logfmt` 한 줄씩 기록한다.

### 멱등성과 부분 실패

- 새 채널이 이미 있으면 새 채널을 만들지 않고 원래 채널만 아카이브 이름으로 바꾼다.
- 아카이브 이름이 이미 다른 채널에 쓰이면 아무 것도 바꾸지 않고 실패(exit 1)로 보고한다(수동 확인 필요).
- 생성 후 이름 변경 전 실패하면 새 채널과 원래 채널이 같은 이름으로 잠시 공존할 수 있다. 다음 실행에서 새 채널을 재사용해 원래 채널만 아카이브한다.
- 이름 변경 후 공지 게시·고정이 실패하면 채널은 아카이브된 상태이고, 로그에 `rotation failed`가 남는다. 공지는 수동으로 고정할 수 있다.
- 어떤 단계에서도 삭제 요청(DELETE)은 보내지 않는다.

### 제약과 미확인

- Discord API는 채널 전체 메시지 수를 주지 않는다. 그래서 회전 판정은 **백업 기준 이후 개수**로 한다. 오래된 채널은 7일 조건에서 걸러지지만, 기준 이후 메시지가 적고 채널이 오래된 경우 백업량이 적을 수 있다.
- 백업 조회는 최대 200페이지(2만 건)에서 멈춘다. 넘으면 경고 로그를 남기고, 그 경우 개수가 충분히 많아 회전으로 이어진다.
- 텍스트 채널(유형 0)만 기본 대상이다. 스레드·포럼·음성 채널은 대상이 아니다.
- 새 채널은 같은 카테고리·권한 덮어쓰기를 복사하고 토픽은 복사하지 않는다(공지가 첫 메시지가 되도록).
- 비공개 채널도 권한 덮어쓰기를 복사하지만, 카테고리·역할 이름이 바뀐 뒤에는 수동 확인이 필요하다.

## 5. 백업과 마스킹

- 경로: `<저장소>/tmp/channel-archive/YYYY-MM-DD-<채널명>.json`·`.md` (`tmp/`는 git 미추적).
- 파일명의 날짜는 실행일(KST)이다. 같은 날 다시 실행하면 그 시점의 더 넓은 스냅샷으로 덮어쓴다(부분 삭제 없음).
- JSON: `schema`, `generated_at`, `cutoff`, `channel`(ID·이름·길드·카테고리·생성), `message_count`, `messages`(ID·작성자·시각·내용·첨부·임베드).
- MD: 사람이 읽는 형식(메시지별 제목 + 내용 펜스). 내용에 같은 백틱이 있어도 깨지지 않게 펜스 길이를 조정한다.
- 마스킹: 저장 전에 아래 패턴을 `[REDACTED]`로 바꾼다(JSON·MD 모두). 키·구조는 남긴다.
  - Discord 봇 토큰, Bearer 토큰, AWS 액세스 키, GitHub·Slack 토큰
  - 개인키 블록
  - URL 쿼리 비밀값(`token=`, `key=`, `sig=` 등)과 `password=`·`token=` 같은 대입문
- 마스킹은 완벽을 보장하지 않는다. 백업 전에 채널에 비밀값을 올리지 않는 것이 우선이다.

## 6. 로그

- 로그: `tools/silent-log` 규격(파일 원본 logfmt 한 줄, 콘솔 표시)을 따른다. 공용 모듈을 그대로 import하며 벤더 사본을 두지 않는다. 콘솔은 `YYYY-MM-DD HH:MM:SS.mmm [channel-ops][ops] 메시지`이고, 파일에는 같은 줄이 logfmt로 남는다.

```text
ts=2026-12-26T09:01:53+09:00 level=info msg="run start" module=ops mode=dry-run guild_id=1 targets=1 cutoff=2026-12-25T00:00:00+09:00
```

- 확인: `grep 'level=error' tmp/channel-ops/channel-ops.log` 또는 로그 파일의 `level=error` 줄만 본다.
- 로그에는 채널 이름·개수·경로만 남기고 토큰·메시지 내용은 남기지 않는다.

## 7. 429·403 처리

- `429`: 본문의 `retry_after`(초)만큼 기다리고 최대 3회 재시도한다(대기 상한 60초). 초과하면 `RateLimited`로 멈추고 그 채널의 백업은 남긴다.
- `403`: `PermissionDenied`로 막힌 작업과 경로를 보고하고 종료 코드 1로 끝낸다. 권한(Manage Channels·Manage Messages)을 확인해 다시 실행한다.
- `401`: 토큰 문제로 보고(exit 2). `404`: 채널/길드 없음으로 보고.

## 8. Windows 작업 스케줄러 등록

`register-task.ps1`은 매일 `04:00`(PC 로컬 시간)에 `channel_ops.py --apply`를 창 없이(`conhost.exe --headless`) 실행한다. 다시 실행하면 같은 작업을 덮어쓴다(멱등).

```powershell
# 드라이런으로 먼저 등록(기본)
powershell -NoProfile -ExecutionPolicy Bypass -File tools/channel-ops/register-task.ps1 -TaskName SilentChannelOps -GuildId 123456789012345678

# 실제 회전까지 허용
powershell -NoProfile -ExecutionPolicy Bypass -File tools/channel-ops/register-task.ps1 -TaskName SilentChannelOps -GuildId 123456789012345678 -Apply

# 확인 / 수동 실행 / 해제
Get-ScheduledTask -TaskName SilentChannelOps | Format-List TaskName, State
Start-ScheduledTask -TaskName SilentChannelOps
Unregister-ScheduledTask -TaskName SilentChannelOps -Confirm:$false
```

- `-Apply`를 주지 않으면 드라이런(백업·계획만)이라 안전하다. 처음에는 드라이런으로 며칠 돌려 로그를 확인한 뒤 `-Apply`로 바꾼다.
- 작업 주체는 `S4U`(세션 0, 창·포커스 없음), 실행 파일은 `conhost.exe --headless` 경유다. 실행 시간 제한 30분, 중복 실행 방지(`IgnoreNew`), 놓치면 다음 기회에 실행(`StartWhenAvailable`)을 쓴다.
- 스케줄 트리거의 04:00은 **PC 로컬 시간**이다. PC가 KST가 아니면 `-Time`을 KST 04:00에 맞게 조정한다.
- 로그: `tmp/channel-ops/channel-ops.log`. 수동 실행은 `Start-ScheduledTask` 후 로그와 종료 코드(`Get-ScheduledTaskInfo`)로 확인한다.
- 등록 스크립트의 기본 경로는 `tools/channel-ops` 기준 저장소 루트의 `tmp/`를 쓴다. 다른 위치에 두려면 `-ArchiveDir`·`-LogFile`로 지정한다.
- 실제 `#hub-main` 등 운영 채널에 적용하는 기준은 [messaging-ops `channel-ops`](../../.agents/skills/messaging-ops/references/channel-ops.md)에 있다. 등록만으로는 바뀌지 않는다(드라이런 기본값).

## 9. 테스트

```bash
python3 -m unittest discover -s tests -v
```

- 마스킹(패턴·MD 포함), 백업 파일·순서, 페이지네이션·상한, 회전 경계(200/201, 7일), 드라이런 무변경, apply 순서(생성→이름 변경→게시→고정), 삭제 요청 없음, 멱등·충돌, 429 재시도·한도, 403 마스킹, 로그 벤더 사본 골든 테스트, 로컬 HTTP 목 서버를 통한 실제 `urllib` 경로를 포함한다.
- 외부 네트워크·실제 Discord 채널을 쓰지 않는다. `--base-url`은 목 서버·테스트용이다.