#!/usr/bin/env python3
# silent-log-exception: Wyoming server ready signal on stdout for supervisor
"""Moonshine tiny-ko Wyoming STT 서버 (정적 준비본, 동적 테스트 전).

HA Wyoming 연동이 쓰는 프로토콜(describe/transcribe/audio-*/transcript)을
구현하고, 인식은 onnx-community/moonshine-tiny-ko-ONNX 모델을
onnxruntime으로 돌린다. 모델 파일은 /data/model 아래에 둔다:
  encoder_model_quantized.onnx, decoder_model_merged_quantized.onnx,
  tokenizer.json
"""
import argparse
import array
import json
import socket
import socketserver
import struct
import threading
from pathlib import Path

MODEL_NAME = "moonshine-tiny-ko"
LANGUAGES = ["ko"]


def encode_event(event_type, data=None, payload=b""):
    data_bytes = json.dumps(data).encode() if data else b""
    header = {"type": event_type, "data_length": len(data_bytes), "payload_length": len(payload)}
    return (json.dumps(header) + "\n").encode() + data_bytes + payload


def read_event(reader):
    line = reader.readline()
    if not line:
        return None, {}, b""
    header = json.loads(line)
    data = reader.read(header["data_length"]) if header.get("data_length") else b""
    payload = reader.read(header["payload_length"]) if header.get("payload_length") else b""
    return header.get("type"), (json.loads(data) if data else {}), payload


def describe_info():
    return {
        "asr": [{
            "name": MODEL_NAME,
            "description": "Moonshine tiny Korean STT",
            "attribution": {"name": "Moonshine AI", "url": "https://huggingface.co/UsefulSensors/moonshine-tiny-ko"},
            "installed": True,
            "languages": LANGUAGES,
            "models": [{
                "name": MODEL_NAME,
                "description": "Moonshine tiny Korean",
                "attribution": {"name": "Moonshine AI", "url": "https://huggingface.co/UsefulSensors/moonshine-tiny-ko"},
                "installed": True,
                "languages": LANGUAGES,
            }],
        }],
        "tts": [],
        "handle": [],
        "intent": [],
        "wake": [],
        "mic": [],
        "snd": [],
        "satellite": None,
    }


class MoonshineTranscriber:
    """onnxruntime 기반 greedy 디코딩. 동적 테스트에서 검증할 부분."""

    def __init__(self, model_dir):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.encoder = ort.InferenceSession(f"{model_dir}/encoder_model_quantized.onnx", providers=["CPUExecutionProvider"])
        self.decoder = ort.InferenceSession(f"{model_dir}/decoder_model_merged_quantized.onnx", providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(f"{model_dir}/tokenizer.json")
        self.lock = threading.Lock()

    def transcribe(self, pcm16_bytes, sample_rate=16000):
        import numpy as np

        samples = array.array("h")
        samples.frombytes(pcm16_bytes)
        audio = np.asarray(samples, dtype=np.float32) / 32768.0
        if sample_rate != 16000 and len(audio):
            ratio = sample_rate / 16000
            audio = audio[:: int(ratio)] if ratio >= 1 else audio
        with self.lock:
            enc_out = self.encoder.run(None, {"input_values": audio[None, :]})[0]
            # decoder merged 그래프의 입력 이름은 동적 테스트에서 실제 모델로 확정한다
            raise NotImplementedError("decoder 입출력 확정은 동적 테스트 단계")
        return ""


class Handler(socketserver.StreamRequestHandler):
    transcriber = None

    def handle(self):
        audio = bytearray()
        rate = 16000
        while True:
            event_type, data, payload = read_event(self.rfile)
            if event_type is None:
                return
            if event_type == "describe":
                self.wfile.write(encode_event("info", describe_info()))
            elif event_type == "audio-start":
                audio = bytearray()
                rate = data.get("rate", 16000)
            elif event_type == "audio-chunk":
                audio.extend(payload)
            elif event_type == "audio-stop":
                try:
                    text = self.transcriber.transcribe(bytes(audio), rate)
                    self.wfile.write(encode_event("transcript", {"text": text}))
                except Exception as err:  # 인식 실패는 error 이벤트로 알린다
                    self.wfile.write(encode_event("error", {"text": str(err), "code": "transcribe-failed"}))
            # transcribe 이벤트는 언어 지정만 받고 응답하지 않는다


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-dir", default="/data/model")
    parser.add_argument("--port", type=int, default=10300)
    args = parser.parse_args()
    Handler.transcriber = MoonshineTranscriber(args.model_dir)
    with socketserver.ThreadingTCPServer(("0.0.0.0", args.port), Handler) as server:
        print(f"Ready: {MODEL_NAME} on {args.port}", flush=True)
        try:
            log_path = Path(__file__).resolve().parent / "wyoming-moonshine-ko.log"
            if log_path.exists() and log_path.stat().st_size > 1_000_000:
                log_path.replace(str(log_path) + ".1")
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(f"Ready: {MODEL_NAME} on {args.port}\n")
        except OSError:  # 로그 파일 쓰기 실패가 STT 서버를 막지 않는다.
            pass
        server.serve_forever()


if __name__ == "__main__":
    main()
