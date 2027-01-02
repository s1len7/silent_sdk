# /// script
# requires-python = ">=3.10"
# dependencies = ["openwakeword", "sherpa-onnx", "edge-tts", "piper-tts", "miniaudio", "sounddevice", "soundfile", "numpy"]
# ///
"""Wake word listener for control-chat-ui.

마이크로 호출어를 듣다가 감지되면 control-chat-ui의 voice 액션을 실행해
대상 앱(Muse/Pickle)의 음성인식(받아쓰기)을 바로 켠다.

사용법:
  uv run tools/silent-hub/control-chat-ui/wakeword.py --profile muse
  uv run tools/silent-hub/control-chat-ui/wakeword.py --profile pickle --model hey_jarvis --threshold 0.5
  uv run tools/silent-hub/control-chat-ui/wakeword.py --profile muse --wav sample.wav --dry-run

모델은 openWakeWord 내장 모델 이름(hey_jarvis, alexa, hey_mycroft 등)이나
직접 학습한 .onnx 파일 경로를 쓴다. 한국어 호출어 모델은 내장돼 있지 않다.
"""
from __future__ import annotations

import argparse
import glob
import math
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "silent-log"))
import silent_log
import core

WAKE_LOG_DIR = os.path.join(str(core._runtime_tmp_dir()), "logs")
os.makedirs(WAKE_LOG_DIR, exist_ok=True)
silent_log.configure(module="control-chat-ui/wakeword", file=os.path.join(WAKE_LOG_DIR, "wakeword.log"))

SAMPLE_RATE = 16000
FRAME = SAMPLE_RATE * 80 // 1000  # 80ms
BEEP_HZ = 880
BEEP_MS = 200
RECORD_MAX_SECONDS = 10.0
RECORD_SILENCE_SECONDS = 1.2
RECORD_SPEECH_RMS = 300
VOICE_LEVEL_BANDS = 16
VOICE_LEVEL_GAIN = 4.0
VOICE_BAND_GAIN = 0.08
INT16_SCALE = 32768.0

# 중단 발화. 공백·구두점·대소문자를 무시하고 비교하므로 'STOP!'도 'stop'과 같다.
CANCEL_PHRASES = (
    "취소", "취소해", "취소해줘",
    "그만", "그만해", "그만둬", "그만해줘",
    "중지", "중지해", "중단", "중단해",
    "정지", "멈춰", "멈춤", "스톱", "스탑",
    "cancel", "stop", "abort", "halt", "never mind",
)


def _compact_phrase(text: str) -> str:
    """비교용으로 공백·구두점을 뺀 소문자 키를 만든다."""
    return "".join(ch for ch in str(text or "").casefold() if ch.isalnum())


_CANCEL_KEYS = frozenset(_compact_phrase(phrase) for phrase in CANCEL_PHRASES)


def is_cancel_phrase(text: str) -> bool:
    """'취소'·'그만'·'stop'처럼 요청을 보내지 않고 끊는 중단 발화인지 판정한다."""
    key = _compact_phrase(text)
    return bool(key) and key in _CANCEL_KEYS


def should_trigger(score: float, threshold: float, now: float, last_trigger: float | None, cooldown: float) -> bool:
    """호출어 점수가 문턱 이상이고 쿨다운이 지났는지 판단한다(첫 감지는 항상 허용)."""
    if score < threshold:
        return False
    if last_trigger is None:
        return True
    return now - last_trigger > cooldown


# 커뮤니티 모델 출처. 파일은 저장소에 넣지 않고 처음 한 번 내려받는다.
MODEL_SOURCES = {
    "ok_nabu": "https://raw.githubusercontent.com/fwartner/home-assistant-wakewords-collection/main/en/ok_nabu/ok_nabu.onnx",
}


def _download_file(url: str, path: str, timeout: int = 30) -> None:
    """Download url to path with an explicit read timeout.

    urlretrieve has no timeout option; this call site sets an explicit 30s
    per-read limit for the model file (device-and-setup.md section 5).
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


def resolve_model_path(model: str) -> str:
    if os.path.isfile(model):
        return model
    # 이 폴더 models/에 둔 모델(예: ok_nabu.onnx)을 먼저 찾는다.
    local = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", f"{model}.onnx")
    if os.path.isfile(local):
        return local
    if model in MODEL_SOURCES:
        os.makedirs(os.path.dirname(local), exist_ok=True)
        silent_log.log("info", "downloading wake word model", model=model, url=MODEL_SOURCES[model])
        _download_file(MODEL_SOURCES[model], local)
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


def _stop_caption_window() -> None:
    """이전 윈도우 캡션 오버레이 프로세스를 닫는다(공용 헬퍼, PID 파일 기준)."""
    core.stop_caption_window()


def _show_caption_window() -> None:
    """공유 캡션 상태(tmp/voice-caption.json)를 윈도우 하단 오버레이로 띄운다."""
    core.spawn_caption_window()


def clear_caption() -> None:
    """공유 캡션과 윈도우 오버레이를 지우고 진단 단계도 비운다.

    재생이 끝난 뒤 diagnostics의 stage가 speaking으로 남지 않게 한다.
    """
    _stage["stage"] = None
    _stage["text"] = None
    _write_diagnostics()
    core.clear_voice_caption()
    _stop_caption_window()


def speak(text: str) -> None:
    import speak as speak_module
    import sounddevice as sd

    audio, sample_rate = speak_module.synthesize_with_fallback(text, speak_module.DEFAULT_VOICE)
    try:
        sd.play(audio, sample_rate)
        sd.wait()
    finally:
        sd.stop()


def announce(text: str) -> bool:
    """TTS 재생 실패가 호출어 리스너 전체를 끊지 않게 로그만 남기고 성공 여부를 돌려준다."""
    try:
        speak(text)
        return True
    except (Exception, SystemExit) as exc:
        silent_log.log("warn", "tts failed", error=str(exc))
        return False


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



_recognizer = None



_stage = {
    "stage": None,
    "text": None,
    "last_score": None,
    "threshold": None,
    "last_detected_at": None,
    "backend": "builtin",
    "model": "ok_nabu",
}


def _write_diagnostics():
    """현재 단계·점수 상태를 tmp/voice-diagnostics.json에 남긴다.

    마이크 생존 하트비트도 이 함수를 쓰므로 stage·text를 지우지 않는다.
    """
    try:
        core.write_voice_diagnostics({
            "updated_at": time.time(),
            "stage": _stage.get("stage"),
            "last_score": _stage.get("last_score"),
            "threshold": _stage.get("threshold"),
            "last_detected_at": _stage.get("last_detected_at"),
            "backend": _stage.get("backend", "builtin"),
            "model": _stage.get("model", "ok_nabu"),
            "text": _stage.get("text"),
        })
    except Exception:
        pass


def set_stage(stage, speaker="", text=None, seconds=None):
    """중간 단계를 진단 파일과 공유 캡션(tmp/voice-caption.json)에 함께 남긴다.

    윈도우 오버레이와 TUI 캡션은 같은 기록을 읽으므로 문구·표시 시간이 어긋나지 않는다.
    text는 이번 단계에만 붙으며, 넘기지 않으면 이전 단계의 본문을 지운다.
    """
    _stage["stage"] = stage
    _stage["text"] = text
    _write_diagnostics()
    record = core.write_voice_caption(stage, speaker=speaker, text=text or "", seconds=seconds)
    if record:
        _show_caption_window()
    silent_log.log("info", "voice stage", stage=stage)
    return record


def record_utterance(stream, max_seconds=RECORD_MAX_SECONDS, silence_seconds=RECORD_SILENCE_SECONDS):
    """호출어 뒤 발화를 녹음한다. 말한 뒤 침묵이 이어지면 멈춘다.

    마이크 프레임을 읽을 때마다 실측 레벨(tmp/voice-level.json)도 함께 기록한다.
    """
    import numpy as np

    frames = []
    silence = 0.0
    spoke = False
    elapsed = 0.0
    while elapsed < max_seconds:
        frame, _ = stream.read(FRAME)
        try:
            write_voice_level(frame)
        except Exception as exc:  # 레벨 기록 실패가 녹음을 멈추지 않게 로그만 남긴다
            silent_log.log("warn", "voice level write failed", error=str(exc))
        frames.append(frame[:, 0].copy())
        elapsed += FRAME / SAMPLE_RATE
        rms = float(np.sqrt(np.mean(frame.astype("float32") ** 2)))
        if rms > RECORD_SPEECH_RMS:
            spoke = True
            silence = 0.0
        elif spoke:
            silence += FRAME / SAMPLE_RATE
            if silence >= silence_seconds:
                break
    audio = np.concatenate(frames).astype("float32") / INT16_SCALE if frames else np.zeros(0, dtype="float32")
    return audio, spoke


def transcribe(audio):
    global _recognizer
    import stt

    if _recognizer is None:
        try:
            _recognizer = stt.create_recognizer()
        except Exception as exc:
            silent_log.log("error", "stt model load failed", error=str(exc))
            raise
    return stt.transcribe_samples(_recognizer, audio, SAMPLE_RATE)



def _foreground_window():
    try:
        import ctypes
        return ctypes.windll.user32.GetForegroundWindow()
    except Exception:
        return None


def _restore_foreground(hwnd):
    if not hwnd:
        return
    try:
        import ctypes
        if ctypes.windll.user32.GetForegroundWindow() != hwnd:
            ctypes.windll.user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def _speak_reply(reply: str, speaker: str, text: str | None = None) -> bool:
    """답변을 재생한다. 성공하면 캡션을 지우고, 실패하면 오류 단계를 남긴다."""
    if announce(reply):
        clear_caption()
        return True
    set_stage("error", speaker=speaker, text=text)
    return False


def trigger_voice(profile: str, dry_run: bool, stream=None, dummy_message: bool = False) -> dict:
    if dry_run:
        return {"ok": True, "dry_run": True, "profile": profile}
    name = speak_name(profile)
    if dummy_message:
        # 테스트 기능: 음성 인식 없이 더미 메시지를 보낸다 (기존 동작 유지)
        # 더미 경로만 앱 UI(server)로 묻고 입력 포커스를 복원하므로 앱 상태·방 선택을 확인한다.
        import server

        status = server.call_tool("chat_status", {"profile": profile})
        reason = unavailable_reason(status)
        if reason:
            message = f"현재 {name}은 {reason} 대화할 수 없습니다."
            silent_log.log("warn", message, profile=profile, reason=reason)
            set_stage("unavailable", speaker=name)
            announce(message)
            clear_caption()
            return {"ok": False, "unavailable": True, "reason": reason, "status": status}
        focus_before = _foreground_window()
        # 기본은 메인 방에서 채팅한다. 사이드 방은 설정 chat_room.mode="side"일 때만 쓴다.
        room_cfg = profile_config(profile).get("chat_room") or {}
        if room_cfg.get("mode") == "side" and room_cfg.get("side_room"):
            server.call_tool("chat_select_room", {"profile": profile, "room": room_cfg["side_room"]})
        elif room_cfg.get("mode", "main") == "main":
            server.call_tool("chat_select_room", {"profile": profile, "room": "__main__"})
        set_stage("asking", speaker=name)
        import datetime

        stamp = datetime.datetime.now().strftime("%H%M%S")
        result = server.call_tool("chat_ask", {"profile": profile, "text": f"테스트 메시지입니다 {stamp}"})
        _restore_foreground(focus_before)
        reply = (result.get("reply") or "").strip()
        if reply:
            set_stage("speaking", speaker=name, seconds=core.caption_speech_seconds(reply))
            _speak_reply(reply, name)
        else:
            set_stage("no_reply", speaker=name)
        return {"dummy": True, "ask": result}
    if stream is None:
        return {"ok": False, "error": "no mic stream for STT"}
    set_stage("recording", speaker=name)
    audio, spoke = record_utterance(stream)
    if not spoke:
        set_stage("no_speech", speaker=name)
        return {"ok": False, "error": "no speech detected"}
    core.write_voice_state("PROCESSING")
    set_stage("recognizing", speaker=name)
    try:
        stt_result = transcribe(audio)
    except Exception as exc:
        silent_log.log("error", "stt failed", error=str(exc))
        set_stage("error", speaker=name)
        return {"ok": False, "error": f"stt failed: {exc}", "stage": "error"}
    text = (stt_result.get("text") or "").strip()
    silent_log.log("info", "stt result", text=text, elapsed_ms=stt_result.get("elapsed_ms"))
    if not text:
        set_stage("uncertain", speaker=name)
        return {"ok": False, "error": "empty transcription", "stt": stt_result}
    if is_cancel_phrase(text):
        silent_log.log("info", "voice request cancelled by stop phrase", text=text)
        set_stage("cancelled", speaker=name, text=text)
        return {"ok": True, "cancelled": True, "text": text, "stt": stt_result}
    # 인식 문구를 따로 띄우지 않고 대기 캡션 본문에 붙인다(오버레이가 곧바로 바뀌어 깜박이지 않게)
    set_stage("asking", speaker=name, text=text)
    # Muse 앱 UIA 경유는 느리고 포커스를 뺏으므로 agent-bridge 콘솔로 직접 묻는다
    try:
        chat = core.send_agent_chat(text)
    except Exception as exc:
        silent_log.log("error", "agent chat failed", error=str(exc))
        set_stage("error", speaker=name, text=text)
        return {"ok": False, "error": f"agent chat failed: {exc}", "text": text}
    result = {"ok": True, "reply": chat.get("reply") or "", "model": chat.get("model")}
    reply = (result.get("reply") or "").strip()
    if reply:
        set_stage("speaking", speaker=name, text=text, seconds=core.caption_speech_seconds(reply))
        _speak_reply(reply, name, text=text)
    else:
        set_stage("no_reply", speaker=name, text=text)
    return {"stt": stt_result, "text": text, "ask": result}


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



def write_voice_level(frame):
    """실제 마이크 프레임의 FFT 대역 에너지를 voice-level.json에 쓴다."""
    import numpy as np

    samples = frame[:, 0].astype("float32") / INT16_SCALE
    level = float(min(1.0, np.sqrt(np.mean(samples ** 2)) * VOICE_LEVEL_GAIN))
    spectrum = np.abs(np.fft.rfft(samples * np.hanning(len(samples))))
    bands = []
    edges = np.geomspace(2, len(spectrum), VOICE_LEVEL_BANDS + 1).astype(int)
    for i in range(VOICE_LEVEL_BANDS):
        seg = spectrum[edges[i]:max(edges[i] + 1, edges[i + 1])]
        bands.append(float(min(1.0, (seg.mean() if len(seg) else 0.0) * VOICE_BAND_GAIN)))
    core.write_voice_level(level, bands)

def run_mic(args) -> int:
    import sounddevice as sd

    model = load_model(args.model, args.vad_threshold)
    silent_log.log("info", "listening", model=args.model, threshold=args.threshold,
                   vad_threshold=args.vad_threshold, profile=args.profile)
    print("say the wake word now", flush=True)
    last_trigger = None
    last_diag_at = 0.0
    last_detected_at = None
    try:
        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=FRAME) as stream:
            while True:
                try:
                    frame, _ = stream.read(FRAME)
                except KeyboardInterrupt:
                    raise
                except Exception as exc:
                    silent_log.log("error", "mic read failed", error=str(exc))
                    set_stage("error", speaker=speak_name(args.profile))
                    return 1
                try:
                    write_voice_level(frame)
                except Exception:
                    pass
                pred = model.predict(frame[:, 0])
                score = max(pred.values()) if pred else 0.0
                if score >= 0.1:  # 후보 점수는 판단할 때마다 남긴다
                    silent_log.log("debug", "wake score", score=round(float(score), 4))
                if time.time() - last_diag_at >= 5.0 or score >= 0.1:
                    last_diag_at = time.time()
                    _stage["last_score"] = round(float(score), 4)
                    _stage["threshold"] = args.threshold
                    _stage["last_detected_at"] = last_detected_at
                    _stage["model"] = args.model
                    _write_diagnostics()
                if should_trigger(score, args.threshold, time.monotonic(), last_trigger, args.cooldown):
                    last_trigger = time.monotonic()
                    last_detected_at = time.time()
                    _stage["last_score"] = round(float(score), 4)
                    _stage["threshold"] = args.threshold
                    _stage["last_detected_at"] = last_detected_at
                    _stage["model"] = args.model
                    core.write_voice_state("LISTENING")
                    silent_log.log("info", "wake word detected", score=round(float(score), 4), profile=args.profile)
                    set_stage("listening", speaker=speak_name(args.profile))
                    try:
                        import winsound
                        winsound.Beep(BEEP_HZ, BEEP_MS)
                    except Exception:
                        pass
                    try:
                        result = trigger_voice(args.profile, args.dry_run, stream=stream, dummy_message=args.dummy_message)
                    except Exception as exc:  # 한 번의 실패로 리스너가 멈추지 않게 기록하고 계속
                        silent_log.log("error", "voice trigger failed", error=str(exc))
                        set_stage("error", speaker=speak_name(args.profile))
                        result = {"ok": False, "error": str(exc)}
                    finally:
                        core.write_voice_state("IDLE")
                    silent_log.log("info", "voice trigger result", result=str(result))
                    model.reset()
    except KeyboardInterrupt:
        silent_log.log("info", "listener stopped", profile=args.profile)
        return 0
    except Exception as exc:
        silent_log.log("error", "mic stream failed", error=str(exc))
        set_stage("error", speaker=speak_name(args.profile))
        print(f"microphone unavailable: {exc}", file=sys.stderr)
        return 1
    finally:
        core.write_voice_state("IDLE")


def _unit_interval(value: str) -> float:
    try:
        num = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"not a number: {value!r}") from exc
    if not math.isfinite(num) or not 0.0 <= num <= 1.0:
        raise argparse.ArgumentTypeError(f"must be between 0 and 1: {value!r}")
    return num


def _non_negative_float(value: str) -> float:
    try:
        num = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"not a number: {value!r}") from exc
    if not math.isfinite(num) or num < 0.0:
        raise argparse.ArgumentTypeError(f"must be 0 or greater: {value!r}")
    return num


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Wake word listener that starts chat voice dictation")
    parser.add_argument("--profile", default="muse", help="App profile name (muse, pickle)")
    parser.add_argument("--model", default="ok_nabu", help="openWakeWord model name or .onnx path")
    parser.add_argument("--threshold", type=_unit_interval, default=0.5)
    parser.add_argument("--vad-threshold", type=_unit_interval, default=0.75,
                        help="Silero VAD gate threshold; 0 disables the gate")
    parser.add_argument("--cooldown", type=_non_negative_float, default=5.0, help="Seconds between triggers")
    parser.add_argument("--wav", default="", help="Test with a wav file instead of the microphone")
    parser.add_argument("--dry-run", action="store_true", help="Detect only, do not start voice dictation")
    parser.add_argument("--dummy-message", action="store_true",
                        help="Test mode: send a dummy message instead of speech recognition")
    args = parser.parse_args(argv)
    if args.wav:
        return run_wav(args)
    return run_mic(args)


if __name__ == "__main__":
    raise SystemExit(main())
