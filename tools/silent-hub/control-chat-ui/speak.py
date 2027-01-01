# /// script
# requires-python = ">=3.10"
# dependencies = ["edge-tts", "piper-tts", "miniaudio", "sounddevice", "soundfile", "numpy"]
# ///
"""Text-to-speech for agent replies (Edge neural voice via edge-tts).

에이전트 답변 텍스트를 한국어 음성으로 합성해 스피커로 들려준다.
기본 음성은 ko-KR-SunHiNeural(여성)이며 온라인 연결이 필요하다.
오프라인 호환용으로 Piper 엔진도 유지한다(--engine piper, 모델은 처음 한 번 내려받음).

사용법:
  uv run tools/silent-hub/control-chat-ui/speak.py "작업이 끝났습니다"
  echo "작업이 끝났습니다" | uv run tools/silent-hub/control-chat-ui/speak.py
  uv run tools/silent-hub/control-chat-ui/speak.py --voice ko-KR-InJoonNeural "작업이 끝났습니다"
  uv run tools/silent-hub/control-chat-ui/speak.py --wav out.wav "작업이 끝났습니다"
"""
from __future__ import annotations

import argparse
import asyncio
import io
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "silent-log"))
import silent_log

silent_log.configure(module="control-chat-ui/speak")
DEFAULT_VOICE = "ko-KR-SunHiNeural"
PIPER_VOICE_NAME = "ko_KR-kss-medium"
PIPER_VOICE_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/ko/ko_KR/kss/medium"


async def _synthesize_mp3(text: str, voice: str) -> bytes:
    import edge_tts

    communicate = edge_tts.Communicate(text, voice)
    chunks = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    return b"".join(chunks)


def synthesize(text: str, voice: str):
    import miniaudio
    import numpy as np

    mp3 = asyncio.run(_synthesize_mp3(text, voice))
    if not mp3:
        raise SystemExit("tts produced no audio")
    decoded = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16)
    audio = np.frombuffer(decoded.samples, dtype=np.int16)
    if decoded.nchannels > 1:
        audio = audio.reshape(-1, decoded.nchannels)[:, 0]
    return audio, decoded.sample_rate


def _download_file(url: str, path: str, timeout: int = 30) -> None:
    """Download url to path with an explicit read timeout.

    urlretrieve has no timeout option. Voice models are large downloads, so this
    call site sets an explicit 30s per-read limit instead of the 5s external
    default (device-and-setup.md section 5).
    """
    import urllib.request

    part = f"{path}.part"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp, open(part, "wb") as out:
            shutil.copyfileobj(resp, out)
        os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)


def synthesize_piper(text: str):
    import numpy as np
    from piper import PiperVoice

    model_dir = os.path.join(HERE, "models")
    os.makedirs(model_dir, exist_ok=True)
    for suffix in (".onnx", ".onnx.json"):
        path = os.path.join(model_dir, f"{PIPER_VOICE_NAME}{suffix}")
        if not os.path.isfile(path):
            silent_log.log("info", "downloading voice model", voice=f"{PIPER_VOICE_NAME}{suffix}")
            _download_file(f"{PIPER_VOICE_BASE}/{PIPER_VOICE_NAME}{suffix}", path)
    voice = PiperVoice.load(os.path.join(model_dir, f"{PIPER_VOICE_NAME}.onnx"))
    chunks = []
    sample_rate = voice.config.sample_rate
    for chunk in voice.synthesize(text):
        chunks.append(np.frombuffer(chunk.audio_int16_bytes, dtype=np.int16))
        sample_rate = chunk.sample_rate
    if not chunks:
        raise SystemExit("tts produced no audio")
    return np.concatenate(chunks), sample_rate


def main() -> int:
    parser = argparse.ArgumentParser(description="Speak agent text with Edge TTS")
    parser.add_argument("text", nargs="*", help="Text to speak (default: read stdin)")
    parser.add_argument("--voice", default=DEFAULT_VOICE, help="Edge voice name")
    parser.add_argument("--engine", choices=["edge", "piper"], default="edge", help="TTS engine (piper = offline)")
    parser.add_argument("--wav", default="", help="Save to wav file instead of playing")
    args = parser.parse_args()

    text = " ".join(args.text).strip() or sys.stdin.read().strip()
    if not text:
        raise SystemExit("no text given")

    audio, sample_rate = synthesize_piper(text) if args.engine == "piper" else synthesize(text, args.voice)
    if args.wav:
        import soundfile as sf

        sf.write(args.wav, audio, sample_rate)
        silent_log.log("info", "tts saved", path=args.wav, voice=args.voice, seconds=round(len(audio) / sample_rate, 1))
    else:
        import sounddevice as sd

        sd.play(audio, sample_rate)
        sd.wait()
        silent_log.log("info", "tts spoke", voice=args.voice, seconds=round(len(audio) / sample_rate, 1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
