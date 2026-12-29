# /// script
# requires-python = ">=3.10"
# dependencies = ["openwakeword", "edge-tts", "piper-tts", "miniaudio", "sounddevice", "soundfile", "numpy"]
# ///
"""Wake word listener for control-chat-ui.

마이크로 호출어를 듣다가 감지되면 control-chat-ui의 voice 액션을 실행해
대상 앱(Muse/Pickle)의 음성인식(받아쓰기)을 바로 켠다.

사용법:
  uv run tools/silent-tray/control-chat-ui/wakeword.py --profile muse
  uv run tools/silent-tray/control-chat-ui/wakeword.py --profile pickle --model hey_jarvis --threshold 0.5
  uv run tools/silent-tray/control-chat-ui/wakeword.py --profile muse --wav sample.wav --dry-run

모델은 openWakeWord 내장 모델 이름(hey_jarvis, alexa, hey_mycroft 등)이나
직접 학습한 .onnx 파일 경로를 쓴다. 한국어 호출어 모델은 내장돼 있지 않다.
"""
from __future__ import annotations

import argparse
import glob
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "silent-log"))
import silent_log

silent_log.configure(module="control-chat-ui/wakeword")

SAMPLE_RATE = 16000
FRAME = SAMPLE_RATE * 80 // 1000  # 80ms
BEEP_HZ = 880
BEEP_MS = 200


# 커뮤니티 모델 출처. 파일은 저장소에 넣지 않고 처음 한 번 내려받는다.
MODEL_SOURCES = {
    "ok_nabu": "https://raw.githubusercontent.com/fwartner/home-assistant-wakewords-collection/main/en/ok_nabu/ok_nabu.onnx",
}


def resolve_model_path(model: str) -> str:
    if os.path.isfile(model):
        return model
    # 이 폴더 models/에 둔 모델(예: ok_nabu.onnx)을 먼저 찾는다.
    local = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", f"{model}.onnx")
    if os.path.isfile(local):
        return local
    if model in MODEL_SOURCES:
        import urllib.request

        os.makedirs(os.path.dirname(local), exist_ok=True)
        silent_log.log("info", "downloading wake word model", model=model, url=MODEL_SOURCES[model])
        urllib.request.urlretrieve(MODEL_SOURCES[model], local)
        return local
    import openwakeword

    base = os.path.join(os.path.dirname(openwakeword.__file__), "resources", "models")
    matches = glob.glob(os.path.join(base, f"{model}*.onnx"))
    if not matches:
        # Windows 패키지에는 모델이 동봉되지 않아 처음 한 번 내려받는다.
        openwakeword.utils.download_models()
        matches = glob.glob(os.path.join(base, f"{model}*.onnx"))
    if not matches:
        raise SystemExit(f"wake word model not found: {model} (looked in {base})")
    return sorted(matches)[0]


def load_model(model: str):
    from openwakeword.model import Model

    return Model(wakeword_model_paths=[resolve_model_path(model)])


def speak_name(profile: str) -> str:
    import json

    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "profiles", f"{profile}.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f).get("speak_name") or profile
    except (OSError, ValueError):
        return profile


def speak(text: str) -> None:
    import speak as speak_module
    import sounddevice as sd

    audio, sample_rate = speak_module.synthesize(text, speak_module.DEFAULT_VOICE)
    sd.play(audio, sample_rate)
    sd.wait()


def unavailable_reason(status: dict) -> str:
    if not status.get("running"):
        return "앱이 실행 중이 아니어서"
    if status.get("window_minimized"):
        return "창이 최소화돼 있어서"
    if status.get("login_state") == "approval":
        return "휴대폰 승인이 필요해서"
    if status.get("login_state") == "in_progress":
        return "로그인 중이어서"
    if status.get("login_screen"):
        return "로그인 화면이어서"
    if status.get("quota_limited"):
        return "사용량 초과로"
    if not status.get("can_send", True):
        return "입력할 수 없는 상태여서"
    return ""


def trigger_voice(profile: str, dry_run: bool) -> dict:
    if dry_run:
        return {"ok": True, "dry_run": True, "profile": profile}
    import server

    status = server.call_tool("chat_status", {"profile": profile})
    reason = unavailable_reason(status)
    if reason:
        name = speak_name(profile)
        message = f"현재 {name}은 {reason} 대화할 수 없습니다."
        silent_log.log("warn", message, profile=profile, reason=reason)
        speak(message)
        return {"ok": False, "unavailable": True, "reason": reason, "status": status}
    return server.call_tool("chat_voice", {"profile": profile})


def run_wav(args) -> int:
    import numpy as np
    import soundfile as sf

    audio, sr = sf.read(args.wav)
    if audio.ndim > 1:
        audio = audio[:, 0]
    n = int(len(audio) * SAMPLE_RATE / sr)
    audio = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio)
    audio = (audio * 32767).astype(np.int16)
    audio = np.concatenate([np.zeros(SAMPLE_RATE, dtype=np.int16), audio, np.zeros(SAMPLE_RATE, dtype=np.int16)])

    model = load_model(args.model)
    best = 0.0
    for i in range(0, len(audio) - FRAME, FRAME):
        pred = model.predict(audio[i:i + FRAME])
        best = max(best, max(pred.values()))
    print(f"max_score={best:.4f} threshold={args.threshold}")
    if best >= args.threshold:
        print(f"wake word detected, triggering voice: profile={args.profile}")
        print(trigger_voice(args.profile, args.dry_run))
        return 0
    print("wake word not detected")
    return 1


def run_mic(args) -> int:
    import sounddevice as sd

    model = load_model(args.model)
    silent_log.log("info", "listening", model=args.model, threshold=args.threshold, profile=args.profile)
    print("say the wake word now", flush=True)
    last_trigger = 0.0
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=FRAME) as stream:
        while True:
            frame, _ = stream.read(FRAME)
            pred = model.predict(frame[:, 0])
            score = max(pred.values())
            if score >= args.threshold and time.time() - last_trigger > args.cooldown:
                last_trigger = time.time()
                silent_log.log("info", "wake word detected", score=round(float(score), 4), profile=args.profile)
                try:
                    import winsound
                    winsound.Beep(BEEP_HZ, BEEP_MS)
                except Exception as exc:  # 비프음 실패는 무시하되 로그는 남김
                    silent_log.log("warn", "beep failed", error=str(exc))
                silent_log.log("info", "voice trigger result", result=str(trigger_voice(args.profile, args.dry_run)))
                model.reset()


def main() -> int:
    parser = argparse.ArgumentParser(description="Wake word listener that starts chat voice dictation")
    parser.add_argument("--profile", default="muse", help="App profile name (muse, pickle)")
    parser.add_argument("--model", default="ok_nabu", help="openWakeWord model name or .onnx path")
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--cooldown", type=float, default=5.0, help="Seconds between triggers")
    parser.add_argument("--wav", default="", help="Test with a wav file instead of the microphone")
    parser.add_argument("--dry-run", action="store_true", help="Detect only, do not start voice dictation")
    args = parser.parse_args()
    if args.wav:
        return run_wav(args)
    return run_mic(args)


if __name__ == "__main__":
    raise SystemExit(main())
