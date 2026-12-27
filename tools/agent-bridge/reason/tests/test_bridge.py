import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bridge import clean_body, parse_messages  # noqa: E402


class ParseMessagesTests(unittest.TestCase):
    def test_parse_empty(self):
        self.assertEqual(parse_messages("No messages."), [])
        self.assertEqual(parse_messages(""), [])

    def test_parse_json(self):
        text = '{"unread":1,"messages":[{"id":"1","from":"a/b","body":"hi"}]}'
        self.assertEqual(
            parse_messages(text),
            [{"id": "1", "from": "a/b", "body": "hi"}],
        )

    def test_parse_reason_message_tag(self):
        text = (
            '<reason-message from="hyeong-il/muse" agent="cli" id="ABC">\n'
            "hello\n</reason-message>"
        )
        self.assertEqual(
            parse_messages(text),
            [{"id": "ABC", "from": "hyeong-il/muse", "body": "hello"}],
        )

    def test_clean_body(self):
        self.assertEqual(
            clean_body('<reason-message from="x" id="1">hi</reason-message>'),
            "hi",
        )


if __name__ == "__main__":
    unittest.main()
