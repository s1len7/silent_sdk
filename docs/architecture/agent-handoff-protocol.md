# Slack 채널 방청소 및 컨텍스트 이관 프로토콜 (`agent-handoff-protocol`)

```mermaid
flowchart LR
    A[1. 기존 채널<br/>스냅샷 .md 생성] --> B[2. git push<br/>docs/architecture/YYYY-MM-DD.md]
    B --> C[3. 기존 채널 이름 변경<br/>*-archive-YYYYMMDD & 보관]
    C --> D[4. 동명 새 채널 생성<br/>+ 봇 초대 & Pin 고정]
```

> **적용 대상**: `#main-hub` 등 멀티 에이전트 협업 채널이 길어져 맥락·비용·가독성을 정리해야 할 때 사용하는 표준 절차입니다.
> **스냅샷 저장 경로**: `docs/architecture/YYYY-MM-DD.md` (같은 날 2회 이상이면 `YYYY-MM-DD-2.md`)

---

## 0. 채널 명명 규칙 (전 채널 영문 소문자 + `-` 통일)

| 접두어 | 용도 | 예시 |
| --- | --- | --- |
| `main-*` | 전사·전 에이전트 공통 메인 채널 | `main-hub` |
| `pair-*` | 특정 에이전트 전용 협의 채널 | `pair-muse-pickle` |
| `proj-*` | 프로젝트·기능별 채널 | `proj-ddns`, `proj-voice-relay` |
| `ops-*` | 알림·로그·모니터링 채널 | `ops-github`, `ops-ci` |
| `*-archive-YYYYMMDD` | 방청소 보관 채널 | `main-hub-archive-20261221` |

---

## 1. 설계 원칙
1. **메시지 1건씩 삭제 대신 새 채널 + 기존 채널 아카이브**: Slack API는 일괄 삭제가 없어 메시지 삭제가 느리고 권한·Rate Limit에 걸립니다. 기존 채널을 아카이브하고 동일 이름의 새 채널을 여는 쪽이 빠르고 안전합니다.
2. **이름이 같아도 채널 ID(`C...`)는 바뀐다**: 설정에는 이름만 두고 시작할 때 이름으로 ID를 다시 찾으면 수동 반영이 필요 없습니다(STEP 4).
3. **3중 컨텍스트 심기**: `silent_sdk` 스냅샷 파일(`.md`) + 새 채널 첫 글 + Pin 고정을 함께 둬서, 로컬 봇(`Cline`·`Hermes`)과 클라우드 봇(`Plug and AI`) 모두가 맥락을 잃지 않게 합니다.

---

## 2. 실행 수도코드

```text
PROCEDURE clean_and_handoff_slack_channel(old_channel_id, channel_name):

  # STEP 1. 기존 채널 /compact -> 정본 스냅샷 생성
  history = fetch_channel_and_threads(old_channel_id)
  snapshot = compact_to_markdown(
      decisions     = extract_final_decisions(history),
      completed     = extract_completed_tasks(history),
      open_threads  = extract_active_tasks_and_owners(history),
      active_rules  = reference("docs/architecture/agent-protocol.md")
  )
  handoff_path = "docs/architecture/" + today("YYYY-MM-DD") + ".md"
  write_file(handoff_path, snapshot)
  git_commit_and_push(handoff_path)  # 비밀값·토큰·개인정보 포함 금지

  # STEP 2. 기존 채널 아카이브 + 새 채널 생성
  # (담당: Pickle_Bot / Muse_Bot — 부재 시 상호 대체 가능; Muse_Bot은 channels:manage/groups:write 보유)
  # (사용자 손 빌리지 않고 직접 수행; 이름 중복을 피하려면 -archive-YYYYMMDD 부여)
  rename_and_archive(old_channel_id, channel_name + "-archive-" + today("YYYYMMDD"))
  new_channel_id = create_channel(channel_name, is_private=false)

  # STEP 3. 에이전트 전원 초대
  # (담당: Pickle_Bot / Muse_Bot — 부재 시 상호 대체 가능; Muse_Bot은 channels:manage/channels:join 보유)
  FOR bot IN [Muse_Bot, Pickle_Bot, Cline_Bot, Hermes, Plug_and_AI]:
      invite_to_channel(new_channel_id, bot)

  # STEP 4. 채널 ID 자동 동기화 (수동 갱신 금지)
  # 원칙: 설정에는 채널 이름만 두고, 각 에이전트는 시작할 때
  # conversations.list로 이름 -> 현재 ID를 다시 찾는다. 채널을 다시
  # 만들어 ID가 바뀌어도 이름이 같으면 설정 변경이 필요 없다.
  # 구현 예: Hermes와 Cline은 .env AGENT_SLACK_ALLOWED_CHANNEL=auto로
  # 봇이 초대된 채널을 시작 시 자동 조회한다.
  # 이름 조회가 안 되는 에이전트만 이 단계에서 ID를 갱신하고, 그 사실을
  # 스냅샷에 남긴다.
  FOR agent IN [Muse_Bot, Pickle_Bot, Cline_Bot, Hermes, Plug_and_AI]:
      resolve_channel_id_by_name(agent, channel_name)  # 시작 시 자동 조회
      IF agent cannot resolve by name:
          update_agent_config(agent, old_channel_id -> new_channel_id)

  # STEP 5. 새 방 첫 글 게시 + 상단 고정(Pin)
  # (담당: Pickle_Bot / Muse_Bot — 부재 시 상호 대체 가능; 둘 다 pins:write 보유)
  first_msg_ts = post_message(new_channel_id, render_summary_for_slack(snapshot, handoff_path))
  pin_message(new_channel_id, first_msg_ts)

  # STEP 6. 전 에이전트 동기화 확인
  post_thread_reply(new_channel_id, first_msg_ts,
      "<!everyone> 방청소 이관 완료. 위 요약과 " + handoff_path + " 확인 후 짧게 접수 답글 남겨 주세요.")

END PROCEDURE
```

---

## 3. 스냅샷 표준 템플릿 (`docs/architecture/YYYY-MM-DD.md`)

```markdown
# Slack 채널 핸드오프 스냅샷 (YYYY-MM-DD)

- **대상 채널**: `#silent-전체` (`구 ID` → `신 ID`)
- **기준 문서**: `docs/architecture/agent-protocol.md`, `docs/architecture/agent-profiles.md`

## 1. 확정된 운영 규칙 (유지)
- ...

## 2. 완료된 주요 작업 (종료)
- ...

## 3. 진행·대기 중인 작업 (인계)
| 항목 | 담당 | 현재 상태 | 다음 액션 |
| --- | --- | --- | --- |
| ... | ... | ... | ... |
```
## 수정 기록

- 2026-12-21: Slack 워크스페이스를 정리하고 에이전트 5종(Muse_Bot, Pickle_Bot, Cline_Bot, Hermes, Plug and AI) 연동과 비공개 협의 채널 `#pair-muse-pickle`을 만들었다. 협업 프로토콜, 에이전트 프로필, DDNS 뼈대, 방청소 이관 프로토콜을 문서 정본으로 올렸고, 실시간 음성 릴레이 `[VOICE_RELAY]` 왕복 약 31초를 실측했다. 당시 핸드오프 스냅샷 파일은 2026-12-23에 이 요약으로 대체하고 삭제했다.

## 관련 문서

- [agent-protocol.md](agent-protocol.md)
- [agent-profiles.md](agent-profiles.md)
- [pickle-constraints.md](pickle-constraints.md)
