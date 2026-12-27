---
name: channel-ops
description: Discord·Slack 채널의 일일 백업, 아카이브(이름 변경·삭제 금지), 새 채널 생성 및 안내 게시를 자동 수행할 때 사용한다.
metadata:
  author: silent
  origin: custom
---

# 채널 운영 자동화 절차 (`channel-ops`)

> 이 문서는 실행 순서(`How · 순서`)를 다룬다. 현재 담당자(정/부)와 채널명 명명법 정본은 [docs/architecture/org-chart.md](../../../docs/architecture/org-chart.md)를 따른다.
> **절대 원칙**: 기존 채널 및 메시지는 **절대 삭제하지 않는다**. 백업 → 아카이브 이름 변경 → 새 채널 생성만 수행한다.

## 1. 실행 주기 및 트리거

- **주기**: 매일 `04:00 KST` (0토큰 스크립트 우선, AI 요약은 필요 시 1회)
- **대상**: [org-chart.md](../../../docs/architecture/org-chart.md)의 표준 소통 채널(`hub-main` 등) 및 운영 채널(`ops-*`, `proj-*`)
- **회전 조건**: 메시지 **200건 초과** 또는 생성 후 **7일 경과**

## 2. 작업 순서

```mermaid
flowchart LR
    A["1. 채널 조회<br/>(REST API)"] --> B{"2. 회전 조건?<br/>(200건↑ / 7일↑)"}
    B -- "아니오" --> C["전날 증분 백업만 저장"]
    B -- "예" --> D["전체 백업<br/>(JSON + MD)"]
    D --> E["기존 채널 이름 변경<br/>archive-YYYY-MM-&lt;이름&gt;"]
    E --> F["새 채널 생성<br/>(&lt;원래이름&gt;)"]
    F --> G["고정 안내 게시<br/>(이전 아카이브 링크 포함)"]
    G --> H["채널 ID 갱신 보고<br/>(팀장·부팀장·지시자)"]
```

1. **채널 상태 조회 (0토큰)**:
   - Discord: `GET /channels/{id}/messages?limit=100` (`before` 페이지네이션으로 전날 이후 메시지 수·최초 시각 확인)
   - Slack: `conversations.history`
2. **백업 저장 (로컬 전용, git 미추적)**:
   - 경로: `tmp/channel-archive/YYYY-MM-DD-<채널명>.{json,md}`
   - 저장 전 토큰·API 키·비밀번호 패턴이 보이면 `[REDACTED]`로 마스킹한다.
3. **아카이브 전환 (삭제 금지)**:
   - 회전 조건 충족 시 기존 채널 이름을 `archive-YYYY-MM-<원래이름>`으로 변경한다.
   - 채널 및 과거 메시지는 그대로 보존한다.
4. **새 채널 생성 및 안내 게시**:
   - 원래 이름(`hub-main` 등)으로 새 채널을 생성한다 (기존 카테고리·공개 범위 유지).
   - 새 채널 첫 메시지로 `[공지]` 양식([agent-report-template.md](../../../docs/guides/agent-report-template.md))을 써서 **이전 아카이브 채널 링크**를 안내하고 고정한다.
5. **감시 대상 ID 갱신 보고**:
   - 채널 ID가 바뀌었으므로 새 채널 ID를 **표준 채널/보고선**으로 공유해, ID 고정 폴링 봇(`Pickle` 등)의 설정이 누락되지 않게 한다.
   - `allowed_channel_ids`가 비어 있는(`[]`) `OpenAgentRelay` 봇들은 공개 채널 생성 시 별도 초대 없이 자동 연결된다.
6. **선택 요약 (AI 개입 최소화)**:
   - 핵심 결정 사항 5~10줄 요약이 필요할 때만, **비밀값·비공개 코드가 없는 공개 채널**에 한해 1회 요약해 새 채널 고정 글에 덧붙인다.

## 3. 예외·장애 처리

- **API `429` (Rate Limit)**: `retry_after`만큼 대기 후 최대 3회 재시도하고, 실패하면 이름 변경/새 채널 생성을 중단하고 백업만 보존한다.
- **권한 부족 (`403`)**: 채널 관리(`Manage Channels`) 권한 누락으로 보고(`what`·`why`)하고 `silent`님께 권한 확인을 요청한다.
- **중복 생성 방지**: 새 채널을 만들기 전에 같은 이름의 활성 채널이 이미 있는지 먼저 조회한다 (멱등성 유지).

## 4. 수도코드

```python
def run_channel_ops(channels, now_kst):
    for ch in channels:
        if ch.name.startswith("archive-"):
            continue

        messages = fetch_messages_since(ch.id, ch.last_backup_id)
        save_masked_backup(f"tmp/channel-archive/{today()}-{ch.name}", messages)

        if not needs_rotation(ch, max_messages=200, max_days=7):
            continue

        archive_name = f"archive-{now_kst:%Y-%m}-{ch.name}"
        if not channel_exists(ch.guild_id, ch.name, active_only=True, exclude_id=ch.id):
            rename_channel(ch.id, archive_name)          # 삭제 금지
            new_ch = create_channel(ch.guild_id, ch.name, category=ch.category_id, public=True)
            post_pinned_notice(new_ch.id, prev_archive=ch.id)
            notify_new_channel_id(old_id=ch.id, new_id=new_ch.id, name=ch.name)
```
