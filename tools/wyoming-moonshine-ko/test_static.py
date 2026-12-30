# silent-log-exception: static smoke test stdout result
import json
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
print("static tests OK")
