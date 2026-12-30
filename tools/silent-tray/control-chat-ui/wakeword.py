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
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "silent-log"))
import silent_log
import core

silent_log.configure(module="control-chat-ui/wakeword", file=os.path.join(os.path.dirname(os.path.abspath(__file__)), "wakeword.log"))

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


def load_model(model: str, vad_threshold: float = 0.75):
    from openwakeword.model import Model

    # vad_threshold: openWakeWord 내장 Silero VAD 관문. 0이면 관문이 꺼진다.
    return Model(wakeword_model_paths=[resolve_model_path(model)], vad_threshold=vad_threshold)


def profile_config(profile: str) -> dict:
    import json

    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "profiles", f"{profile}.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def speak_name(profile: str) -> str:
    return profile_config(profile).get("speak_name") or profile


_caption_proc = None


def show_caption(text: str, seconds: int = 3) -> None:
    """화면 하단 캡션으로 지금 무슨 일이 일어나는지 알린다."""
    import subprocess

    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "caption.ps1")
    # 이전 캡션을 먼저 닫아 겹치지 않게 한다.
    global _caption_proc
    try:
        if _caption_proc and _caption_proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(_caption_proc.pid), "/T", "/F"],
                           capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        pass
    try:
        _caption_proc = subprocess.Popen(
            ["conhost.exe", "--headless", "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", script, "-Text", text, "-Seconds", str(seconds)],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError:
        pass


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
    name = speak_name(profile)
    # 기본은 메인 방에서 채팅한다. 사이드 방은 설정 chat_room.mode="side"일 때만 쓴다.
    room_cfg = profile_config(profile).get("chat_room") or {}
    if room_cfg.get("mode") == "side" and room_cfg.get("side_room"):
        server.call_tool("chat_select_room", {"profile": profile, "room": room_cfg["side_room"]})
    elif room_cfg.get("mode", "main") == "main":
        server.call_tool("chat_select_room", {"profile": profile, "room": "__main__"})
    show_caption(f"{name} 받아쓰기 켜는 중")
    voice = server.call_tool("chat_voice", {"profile": profile})
    show_caption(f"{name} 답변 대기 중", seconds=120)
    import datetime

    stamp = datetime.datetime.now().strftime("%H%M%S")
    result = server.call_tool("chat_ask", {"profile": profile, "text": f"테스트 메시지입니다 {stamp}"})
    reply = (result.get("reply") or "").strip()
    if reply:
        show_caption(f"{name} 답변 수신, 음성 변환 중")
        show_caption(f"{name} 답변 재생 중")
        speak(reply)
    else:
        show_caption(f"{name} 답변 없음")
    return {"voice": voice, "ask": result}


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

    model = load_model(args.model, args.vad_threshold)
    best = 0.0
    for i in range(0, len(audio) - FRAME, FRAME):
        pred = model.predict(audio[i:i + FRAME])
        best = max(best, max(pred.values()))
    print(f"max_score={best:.4f} threshold={args.threshold} vad_threshold={args.vad_threshold}")
    if best >= args.threshold:
        print(f"wake word detected, triggering voice: profile={args.profile}")
        print(trigger_voice(args.profile, args.dry_run))
        return 0
    print("wake word not detected")
    return 1


def run_mic(args) -> int:
    import sounddevice as sd

    model = load_model(args.model, args.vad_threshold)
    silent_log.log("info", "listening", model=args.model, threshold=args.threshold,
                   vad_threshold=args.vad_threshold, profile=args.profile)
    print("say the wake word now", flush=True)
    last_trigger = 0.0
    last_diag_at = 0.0
    last_detected_at = None
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=FRAME) as stream:
        while True:
            frame, _ = stream.read(FRAME)
            pred = model.predict(frame[:, 0])
            score = max(pred.values())
            if score >= 0.1:  # 후보 점수는 판단할 때마다 남긴다
                silent_log.log("debug", "wake score", score=round(float(score), 4))
            if time.time() - last_diag_at >= 5.0 or score >= 0.1:
                last_diag_at = time.time()
                try:
                    core.write_voice_diagnostics({
                        "updated_at": last_diag_at,
                        "last_score": round(float(score), 4),
                        "threshold": args.threshold,
                        "last_detected_at": last_detected_at,
                        "backend": "builtin",
                        "model": args.model,
                    })
                except Exception:
                    pass
            if score >= args.threshold and time.time() - last_trigger > args.cooldown:
                last_trigger = time.time()
                last_detected_at = last_trigger
                core.write_voice_state("LISTENING")
                silent_log.log("info", "wake word detected", score=round(float(score), 4), profile=args.profile)
                show_caption(f"{speak_name(args.profile)} 듣는 중")
                try:
                    import winsound
                    winsound.Beep(BEEP_HZ, BEEP_MS)
                except Exception:
                    pass
                try:
                    result = trigger_voice(args.profile, args.dry_run)
                except Exception as exc:  # 한 번의 실패로 리스너가 멈추지 않게 기록하고 계속
                    silent_log.log("error", "voice trigger failed", error=str(exc))
                    result = {"ok": False, "error": str(exc)}
                finally:
                    core.write_voice_state("IDLE")
                silent_log.log("info", "voice trigger result", result=str(result))
                model.reset()


def main() -> int:
    parser = argparse.ArgumentParser(description="Wake word listener that starts chat voice dictation")
    parser.add_argument("--profile", default="muse", help="App profile name (muse, pickle)")
    parser.add_argument("--model", default="ok_nabu", help="openWakeWord model name or .onnx path")
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--vad-threshold", type=float, default=0.75,
                        help="Silero VAD gate threshold; 0 disables the gate")
    parser.add_argument("--cooldown", type=float, default=5.0, help="Seconds between triggers")
    parser.add_argument("--wav", default="", help="Test with a wav file instead of the microphone")
    parser.add_argument("--dry-run", action="store_true", help="Detect only, do not start voice dictation")
    args = parser.parse_args()
    if args.wav:
        return run_wav(args)
    return run_mic(args)


if __name__ == "__main__":
    raise SystemExit(main())
