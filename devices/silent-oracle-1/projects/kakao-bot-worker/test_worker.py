#!/usr/bin/env python3
# worker.py 단위 테스트. 네트워크는 가짜로 대체한다.
import json
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker as w

ENV = {
    "SUPABASE_URL": "https://example.supabase.co",
    "SUPABASE_SERVICE_ROLE_KEY": "sb_secret_test",
    "KAKAO_BOT_TOKEN": "bot-token-test",
    "KNOWLEDGE_DB": ":memory:",
}


def fresh_row(**overrides):
    row = {
        "event_id": "evt-1",
        "event_type": "MESSAGE_CREATE",
        "payload": {
            "op": 0,
            "t": "MESSAGE_CREATE",
            "d": {"content": "안녕", "callbackToken": "cb-test"},
        },
        "attempts": 0,
        "received_at": datetime.now(timezone.utc).isoformat(),
    }
    row.update(overrides)
    return row


def run_case(row, callback_status=200, callback_body=None):
    calls = []
    original = w.http_json

    def fake(method, url, headers, body=None, timeout=10):
        calls.append((method, url, headers, body))
        if url == w.CALLBACK_URL:
            return (
                callback_status,
                callback_body or {"totalCount": 1, "sendCount": 1, "errorCount": 0},
                "",
            )
        return 204, None, ""

    w.http_json = fake
    try:
        w.Worker(ENV).process(row)
    finally:
        w.http_json = original
    return calls


def patches(calls):
    return [c[3] for c in calls if c[0] == "PATCH"]


def reply_text(calls):
    callback = [c for c in calls if c[1] == w.CALLBACK_URL]
    assert len(callback) == 1, calls
    return callback[0][3]["skillResponse"]["template"]["outputs"][0]["simpleText"][
        "text"
    ]


def main():
    # 알 수 없는 명령: 안내와 도움말 유도, 콜백 헤더·done 전이
    calls = run_case(fresh_row())
    callback = [c for c in calls if c[1] == w.CALLBACK_URL]
    assert len(callback) == 1, calls
    _, _, headers, body = callback[0]
    assert headers["Authorization"] == "KakaoAK bot-token-test"
    assert headers["X-Bot-Callback-Token"] == "cb-test"
    text = body["skillResponse"]["template"]["outputs"][0]["simpleText"]["text"]
    assert "알 수 없는 명령" in text and "도움말" in text, text
    assert patches(calls)[-1]["status"] == "done"

    # 실제 저장 형태: Cloudflare Worker가 body.d만 저장해 최상위에 있다
    flat = fresh_row(
        payload={
            "id": "evt-1",
            "content": "에코 시험",
            "callbackToken": "cb-flat",
            "isChannelChatroom": False,
        }
    )
    calls = run_case(flat)
    callback = [c for c in calls if c[1] == w.CALLBACK_URL]
    assert len(callback) == 1, calls
    assert callback[0][2]["X-Bot-Callback-Token"] == "cb-flat"
    assert reply_text(calls) == "시험"
    assert patches(calls)[-1]["status"] == "done"

    # 라우터: 도움말·빈 호출·에코 인자 없음
    worker = w.Worker(ENV)
    for content in ("도움말", "", "   ", "@silent 도움말"):
        template, result = worker.route(content, "user-1")
        assert result == "help", content
        card = template["outputs"][0]["textCard"]
        assert "저장" in card["description"] and "번역" in card["description"]
        # 퀵리플라이는 채널채팅 전용이라 단체방 답장에 넣지 않는다
        assert "quickReplies" not in template
        buttons = card["buttons"]
        assert 1 <= len(buttons) <= 3
        assert all(b["action"] == "message" and b["messageText"] for b in buttons)
    # 버튼 발화가 멘션과 함께 와도 라우터가 처리한다
    assert worker.route("@silent 에코 버튼", "user-1") == ("버튼", "echo")
    assert worker.route("에코", "user-1")[1] == "echo_usage"
    assert worker.route("에코 여러 단어 문장", "user-1") == ("여러 단어 문장", "echo")
    assert w.parse_command("도움말") == ("도움말", "")

    # 권한 틀: 실행 계열은 소유자만, 소유자 미설정이면 전부 거부
    original_exec = w.EXEC_COMMANDS
    w.EXEC_COMMANDS = {"실행"}
    try:
        no_owner = w.Worker(ENV)
        assert no_owner.route("실행", "anyone")[1] == "denied_no_owner"
        owned = w.Worker({**ENV, "OWNER_BOT_USER_KEY": "owner-key"})
        assert owned.route("실행", "other")[1] == "denied_not_owner"
        assert owned.route("실행", "owner-key")[1] == "exec_not_implemented"
        # 조회 명령은 소유자가 아니어도 된다
        assert owned.route("도움말", "other")[1] == "help"
    finally:
        w.EXEC_COMMANDS = original_exec

    # 호출 제한: 분당 한도 초과 시 안내 답장, 시간 경과 후 회복
    limited_env = {**ENV, "RATE_LIMIT_PER_MINUTE": "2"}
    calls = []
    original = w.http_json

    def fake(method, url, headers, body=None, timeout=10):
        calls.append((method, url, headers, body))
        if url == w.CALLBACK_URL:
            return 200, {"totalCount": 1, "sendCount": 1, "errorCount": 0}, ""
        return 204, None, ""

    w.http_json = fake
    try:
        limited = w.Worker(limited_env)
        clock = [1000.0]
        limited._now = lambda: clock[0]
        row = fresh_row(
            payload={
                "content": "도움말",
                "callbackToken": "cb-rl",
                "botUserKey": "user-rl",
                "botGroupKey": "group-1",
            }
        )
        limited.process(row)
        limited.process(row)
        calls.clear()
        limited.process(row)
        assert "호출이 너무 잦습니다" in reply_text(calls)
        clock[0] += 61
        calls.clear()
        limited.process(row)
        assert "textCard" in json.dumps(
            [c for c in calls if c[1] == w.CALLBACK_URL][0][3], ensure_ascii=False
        )
        # 다른 사용자는 제한에 걸리지 않는다
        other = fresh_row(
            payload={
                "content": "도움말",
                "callbackToken": "cb-rl2",
                "botUserKey": "user-other",
                "botGroupKey": "group-1",
            }
        )
        calls.clear()
        limited.process(other)
        assert "textCard" in json.dumps(
            [c for c in calls if c[1] == w.CALLBACK_URL][0][3], ensure_ascii=False
        )
    finally:
        w.http_json = original

    # 콜백 실패: failed 전이와 attempts 증가
    calls = run_case(fresh_row(), callback_status=400, callback_body={"code": -1})
    last = patches(calls)[-1]
    assert last["status"] == "failed" and last["attempts"] == 1, last
    assert "400" in last["last_error"]

    # 만료 이벤트: 콜백 없이 failed
    old = fresh_row(
        received_at=(datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    )
    calls = run_case(old)
    assert not [c for c in calls if c[1] == w.CALLBACK_URL]
    assert patches(calls)[-1]["last_error"] == "callback token expired"

    # 메시지 아닌 이벤트: 콜백 없이 done
    calls = run_case(fresh_row(event_type="LEAVE"))
    assert not [c for c in calls if c[1] == w.CALLBACK_URL]
    assert patches(calls)[-1]["status"] == "done"

    # 새 형식 키는 Bearer를 붙이지 않는다
    assert "Authorization" not in w.supabase_headers("sb_secret_x")
    assert w.supabase_headers("eyJhbGciOiJIUzI1NiJ9.x.y")["Authorization"].startswith(
        "Bearer "
    )

    # MVP: 메모 저장·찾기·질문은 방별로 갈린다
    mvp = w.Worker(ENV)
    template, result = mvp.route(
        "저장 회의 메모: 금요일 배포 확정", "user-1", "group-a"
    )
    assert result == "saved_memo", template
    assert "저장했습니다" in template["outputs"][0]["textCard"]["title"]
    template, result = mvp.route("찾기 배포", "user-1", "group-a")
    assert result == "search", template
    card = template["outputs"][0]["listCard"]
    assert "금요일 배포 확정" in json.dumps(card, ensure_ascii=False), card
    text, result = mvp.route("찾기 배포", "user-1", "group-b")
    assert result == "search_empty", text
    template, result = mvp.route("질문 배포 언제야?", "user-1", "group-a")
    assert result == "question", template
    card = template["outputs"][0]["listCard"]
    assert "근거" in card["header"]["title"], card
    assert mvp.route("저장", "user-1", "group-a")[1] == "save_usage"
    assert mvp.route("찾기", "user-1", "group-a")[1] == "search_usage"
    assert mvp.route("질문", "user-1", "group-a")[1] == "question_usage"
    assert "저장" in w.HELP_TEXT and "번역" in w.HELP_TEXT

    # MVP: 링크 저장은 제목·요약·출처를 함께 저장한다
    original_fetch = w.fetch_page
    w.fetch_page = lambda url: (
        "예시 제목",
        "첫 문장입니다. 둘째 문장입니다. 셋째 문장입니다.",
    )
    try:
        template, result = mvp.route(
            "저장 https://example.com/post", "user-1", "group-a"
        )
    finally:
        w.fetch_page = original_fetch
    assert result == "saved_link", template
    card = template["outputs"][0]["textCard"]
    assert "예시 제목" in card["title"], card
    assert card["buttons"][0]["action"] == "webLink"
    assert card["buttons"][0]["webLinkUrl"] == "https://example.com/post"
    template, result = mvp.route("찾기 예시", "user-1", "group-a")
    card = template["outputs"][0]["listCard"]
    assert "예시 제목" in json.dumps(card, ensure_ascii=False), card
    # 출처 링크 버튼과 항목 링크가 붙는다
    assert any(
        b.get("webLinkUrl") == "https://example.com/post" for b in card["buttons"]
    )
    assert any(
        i.get("link", {}).get("web") == "https://example.com/post"
        for i in card["items"]
    )

    # 페이지 추출·요약·내부 주소 차단
    title, body = w.extract_page(
        "<html><head><title>제목</title><style>x</style></head>"
        "<body><script>bad</script><p>본문 문장입니다.</p></body></html>"
    )
    assert title == "제목" and "본문 문장입니다" in body and "bad" not in body
    assert w.summarize("가. 나. 다.", limit=3) == "가."
    assert not w._is_public_host("127.0.0.1")
    assert not w._is_public_host("localhost")
    assert w._is_public_host("example.com")

    # MVP: 번역은 한글→베트남어, 그 외→한국어. 키 없으면 안내
    assert mvp.route("번역 안녕하세요", "user-1", "group-a")[1] == "translate_no_key"
    assert mvp.route("번역", "user-1", "group-a")[1] == "translate_usage"
    translator = w.Worker({**ENV, "AZURE_TRANSLATOR_API_KEY": "azure-test"})
    seen = []
    original_http = w.http_json

    def fake_translate(method, url, headers, body=None, timeout=10):
        seen.append((url, headers, body))
        return (
            200,
            [
                {
                    "detectedLanguage": {"language": "ko"},
                    "translations": [{"text": "Xin chào", "to": "vi"}],
                }
            ],
            "",
        )

    w.http_json = fake_translate
    try:
        text, result = translator.route("번역 안녕하세요", "user-1", "group-a")
    finally:
        w.http_json = original_http
    assert result == "translated" and "Xin chào" in text, text
    assert (
        "to=vi" in seen[0][0]
        and seen[0][1]["Ocp-Apim-Subscription-Key"] == "azure-test"
    )

    # 삭제: 찾기 번호로 지우고, 다른 방 항목은 지울 수 없다
    deleter = w.Worker(ENV)
    deleter.route("저장 회의 메모: 금요일 배포 확정", "user-1", "group-a")
    deleter.route("저장 회의 메모: 월요일 점검", "user-1", "group-a")
    deleter.route("저장 다른 방 메모", "user-1", "group-b")
    template, result = deleter.route("찾기 회의", "user-1", "group-a")
    assert result == "search"
    titles = [i["title"] for i in template["outputs"][0]["listCard"]["items"]]
    assert all(t.startswith("[") and "]" in t for t in titles), titles
    first_id = titles[0].split("]")[0].lstrip("[")
    # 다른 방에서 같은 번호를 지우려 하면 거부되고 원본이 남는다
    text, result = deleter.route(f"삭제 {first_id}", "user-1", "group-b")
    assert result == "delete_empty", text
    text, result = deleter.route(f"삭제 {first_id}", "user-1", "group-a")
    assert result == "deleted" and "삭제했습니다" in text, text
    text, result = deleter.route(f"삭제 {first_id}", "user-1", "group-a")
    assert result == "delete_empty", text
    # 검색어가 여러 건 걸리면 지우지 않고 번호를 고르게 한다
    deleter.route("저장 배포 체크리스트", "user-1", "group-a")
    deleter.route("저장 배포 회고", "user-1", "group-a")
    template, result = deleter.route("삭제 배포", "user-1", "group-a")
    assert result == "delete_ambiguous", template
    assert deleter.route("찾기 배포", "user-1", "group-a")[1] == "search"
    # 검색어가 한 건만 걸리면 바로 지운다
    text, result = deleter.route("삭제 회고", "user-1", "group-a")
    assert result == "deleted", text
    assert deleter.route("삭제", "user-1", "group-a")[1] == "delete_usage"
    assert deleter.route("삭제 없는것", "user-1", "group-a")[1] == "delete_empty"
    assert "삭제" in w.HELP_TEXT

    # 자동 삭제: 기간 경계(정확히 30일·90일 전은 남고, 그보다 오래되면 지운다)
    now = datetime(2027, 1, 31, tzinfo=timezone.utc)
    assert w.retention_cutoff(now, 30) == datetime(2027, 1, 1, tzinfo=timezone.utc)
    lines = [
        "time=2026-11-01T00:00:00+00:00 level=info msg=old\n",
        "time=2026-11-02T00:00:00+00:00 level=info msg=boundary\n",
        "time=2027-01-31T00:00:00+00:00 level=info msg=now\n",
        "시각 없는 줄\n",
    ]
    kept, removed = w.prune_log_lines(lines, w.retention_cutoff(now, 90))
    assert removed == 1 and len(kept) == 3, (kept, removed)
    assert "boundary" in kept[0]

    # 자동 삭제 실행: 큐 이벤트 DELETE 질의와 로그 파일 정리를 함께 한다
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        log_path = os.path.join(tmp, "worker.log")
        with open(log_path, "w", encoding="utf-8") as f:
            f.writelines(lines)
        cleaner = w.Worker({**ENV, "LOG_FILE": log_path})
        seen = []
        original_http = w.http_json

        def fake_delete(method, url, headers, body=None, timeout=10):
            seen.append((method, url))
            return 200, [{"event_id": "old-1"}, {"event_id": "old-2"}], ""

        w.http_json = fake_delete
        try:
            removed_events, removed_lines = cleaner.cleanup(now=now)
        finally:
            w.http_json = original_http
        assert (removed_events, removed_lines) == (2, 1), (
            removed_events,
            removed_lines,
        )
        assert seen[0][0] == "DELETE" and "bot_events" in seen[0][1]
        assert "received_at=lt.2027-01-01" in seen[0][1], seen
        with open(log_path, encoding="utf-8") as f:
            remaining = f.read()
        assert "msg=old" not in remaining and "boundary" in remaining
    # 기간 환경변수로 조정된다
    tuned = w.Worker(
        {
            **ENV,
            "EVENT_RETENTION_DAYS": "7",
            "LOG_RETENTION_DAYS": "14",
            "CLEANUP_INTERVAL_SECONDS": "60",
        }
    )
    assert (
        tuned.event_retention_days,
        tuned.log_retention_days,
        tuned.cleanup_interval_seconds,
    ) == (7, 14, 60.0)

    print("ALL PASS")


if __name__ == "__main__":
    main()
