# silent-log-exception: static smoke test stdout result
import json
import pathlib
import sys
import tempfile
from unittest import mock

import wyoming_moonshine_ko as m

# 이벤트 인코딩 왕복
raw = m.encode_event("transcript", {"text": "거실 불 꺼줘"})
header_line, rest = raw.split(b"\n", 1)
header = json.loads(header_line)
assert header["type"] == "transcript"
assert json.loads(rest[: header["data_length"]])["text"] == "거실 불 꺼줘"

# describe 정보에 한국어 모델이 광고되는지
info = m.describe_info()
assert info["asr"][0]["languages"] == ["ko"]
assert info["asr"][0]["models"][0]["name"] == "moonshine-tiny-ko"

# main()은 서버 with 블록 안에서 serve_forever()를 호출해야 한다.
events = []


class FakeServer:
    def __init__(self, address, handler):
        events.append("init")

    def __enter__(self):
        events.append("enter")
        return self

    def __exit__(self, *exc):
        events.append("exit")

    def serve_forever(self):
        events.append("serve_forever")


with tempfile.TemporaryDirectory() as td:
    class FakePath:
        def __init__(self, *_args, **_kwargs):
            pass

        def resolve(self):
            return self

        @property
        def parent(self):
            return pathlib.Path(td)

        def __truediv__(self, name):
            return pathlib.Path(td) / name

    with mock.patch.object(m, "MoonshineTranscriber", return_value=mock.Mock()), \
            mock.patch.object(m, "Path", FakePath), \
            mock.patch.object(m.socketserver, "ThreadingTCPServer", FakeServer), \
            mock.patch.object(sys, "argv", ["wyoming_moonshine_ko.py", "--port", "10300"]):
        m.main()

assert events == ["init", "enter", "serve_forever", "exit"], events
print("static tests OK")
