import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bridge import clean_body, parse_messages  # noqa: E402


def test_parse_empty():
    assert parse_messages("No messages.") == []
    assert parse_messages("") == []


def test_parse_json():
    text = '{"unread":1,"messages":[{"id":"1","from":"a/b","body":"hi"}]}'
    assert parse_messages(text) == [{"id": "1", "from": "a/b", "body": "hi"}]


def test_parse_reason_message_tag():
    text = '<reason-message from="hyeong-il/muse" agent="cli" id="ABC">\nhello\n</reason-message>'
    assert parse_messages(text) == [{"id": "ABC", "from": "hyeong-il/muse", "body": "hello"}]


def test_clean_body():
    assert clean_body('<reason-message from="x" id="1">hi</reason-message>') == "hi"
