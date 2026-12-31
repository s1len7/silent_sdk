# /// script
# requires-python = ">=3.10"
# dependencies = ["openwakeword", "sherpa-onnx", "edge-tts", "piper-tts", "miniaudio", "sounddevice", "soundfile", "numpy"]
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
import queue
import subprocess
import sys
import threading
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
RECORD_MAX_SECONDS = 10.0
RECORD_SILENCE_SECONDS = 1.2
RECORD_SPEECH_RMS = 300
VOICE_LEVEL_BANDS = 16
VOICE_LEVEL_GAIN = 4.0
VOICE_BAND_GAIN = 0.08
INT16_SCALE = 32768.0
# 리더 스레드가 밀린 프레임을 버리며 유지하는 큐 길이(80ms 프레임 기준 약 0.64초)
VOICE_FRAME_QUEUE_MAX = 8
MIC_QUEUE_WAIT_SECONDS = 0.5
MIC_READER_JOIN_SECONDS = 2.0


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


def _stop_caption_window() -> None:
    """이전 윈도우 캡션 오버레이 프로세스를 닫는다."""
    global _caption_proc
    try:
        if _caption_proc and _caption_proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(_caption_proc.pid), "/T", "/F"],
                           capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        pass
    _caption_proc = None


def _show_caption_window() -> None:
    """공유 캡션 상태(tmp/voice-caption.json)를 윈도우 하단 오버레이로 띄운다."""
    global _caption_proc
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "caption.ps1")
    # 이전 캡션을 먼저 닫아 겹치지 않게 한다.
    _stop_caption_window()
    try:
        _caption_proc = subprocess.Popen(
            ["conhost.exe", "--headless", "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", script, "-StatePath", str(core.voice_caption_path())],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError:
        pass


def clear_caption() -> None:
    """공유 캡션과 윈도우 오버레이를 함께 지운다."""
    core.clear_voice_caption()
    _stop_caption_window()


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


class MicFrameReader:
    """마이크 입력을 전담하는 리더 스레드와 프레임 큐.

    리더 스레드가 stream.read(FRAME)을 계속 호출해 매 프레임 실측 레벨을 쓰므로
    상태 확인·STT·답변 대기 중에도 tmp/voice-level.json이 끊기지 않는다.
    읽은 프레임은 큐에 넣고 웨이크워드 루프와 record_utterance가 꺼내 쓴다.
    """

    def __init__(self, stream, max_frames=VOICE_FRAME_QUEUE_MAX):
        self._stream = stream
        self._queue = queue.Queue(maxsize=max_frames)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="mic-frame-reader", daemon=True)

    def start(self):
        self._thread.start()
        return self

    def is_alive(self):
        return self._thread.is_alive()

    def _run(self):
        while not self._stop.is_set():
            try:
                frame, _ = self._stream.read(FRAME)
            except Exception as exc:  # 스트림이 닫히면 리더를 끝낸다 (정상 종료는 finally의 stop이 표시)
                if not self._stop.is_set():
                    silent_log.log("warn", "mic read failed", error=str(exc))
                break
            try:
                write_voice_level(frame)
            except Exception as exc:  # 레벨 기록 실패가 마이크 읽기와 웨이크워드를 멈추지 않게 한다
                silent_log.log("warn", "voice level write failed", error=str(exc))
            self._push_latest(frame)

    def _push_latest(self, frame):
        """큐가 가득 차면 가장 오래된 프레임을 버리고 최신 프레임을 넣는다(리더는 블록하지 않는다)."""
        try:
            self._queue.put_nowait(frame)
            return
        except queue.Full:  # 소비자가 밀려 있으면 가장 오래된 프레임부터 버린다
            pass
        try:
            self._queue.get_nowait()
        except queue.Empty:  # 소비자가 그사이 비웠으면 바로 넣는다
            pass
        try:
            self._queue.put_nowait(frame)
        except queue.Full:  # 이번 프레임도 못 넣으면 버린다 (레벨은 이미 기록됨)
            pass

    def read_frame(self, timeout=MIC_QUEUE_WAIT_SECONDS):
        """큐에서 다음 프레임을 꺼낸다. 시간 안에 들어오지 않으면 None."""
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:  # 아직 새 프레임이 들어오지 않음
            return None

    def drain(self):
        """밀린 프레임을 모두 버린다(대화 중 소비되지 않은 과거 소리)."""
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:  # 비었으면 완료
                return

    def stop(self):
        """리더 스레드를 멈추고 잠시 기다린다(진행 중인 read가 끝나면 스스로 종료)."""
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=MIC_READER_JOIN_SECONDS)
        if self._thread.is_alive():
            silent_log.log("warn", "mic reader did not stop in time")


def record_utterance(stream, max_seconds=RECORD_MAX_SECONDS, silence_seconds=RECORD_SILENCE_SECONDS):
    """호출어 뒤 발화를 녹음한다. 말한 뒤 침묵이 이어지면 멈춘다.

    MicFrameReader를 넘기면 리더 스레드가 레벨을 대신 기록하므로 큐에서 프레임만 꺼내고,
    일반 마이크 스트림을 넘기면 여기서 직접 읽어 매 프레임 레벨도 기록한다(단독 호출·테스트용).
    """
    import numpy as np

    from_reader = isinstance(stream, MicFrameReader)
    frames = []
    silence = 0.0
    spoke = False
    elapsed = 0.0
    while elapsed < max_seconds:
        if from_reader:
            frame = stream.read_frame()
            if frame is None:
                if not stream.is_alive():
                    break
                continue
        else:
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
        _recognizer = stt.create_recognizer()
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

def trigger_voice(profile: str, dry_run: bool, stream=None, dummy_message: bool = False) -> dict:
    if dry_run:
        return {"ok": True, "dry_run": True, "profile": profile}
    import server

    status = server.call_tool("chat_status", {"profile": profile})
    reason = unavailable_reason(status)
    name = speak_name(profile)
    if reason:
        message = f"현재 {name}은 {reason} 대화할 수 없습니다."
        silent_log.log("warn", message, profile=profile, reason=reason)
        set_stage("unavailable", speaker=name)
        speak(message)
        clear_caption()
        return {"ok": False, "unavailable": True, "reason": reason, "status": status}
    focus_before = _foreground_window()
    # 기본은 메인 방에서 채팅한다. 사이드 방은 설정 chat_room.mode="side"일 때만 쓴다.
    room_cfg = profile_config(profile).get("chat_room") or {}
    if room_cfg.get("mode") == "side" and room_cfg.get("side_room"):
        server.call_tool("chat_select_room", {"profile": profile, "room": room_cfg["side_room"]})
    elif room_cfg.get("mode", "main") == "main":
        server.call_tool("chat_select_room", {"profile": profile, "room": "__main__"})
    if dummy_message:
        # 테스트 기능: 음성 인식 없이 더미 메시지를 보낸다 (기존 동작 유지)
        set_stage("asking", speaker=name)
        import datetime

        stamp = datetime.datetime.now().strftime("%H%M%S")
        result = server.call_tool("chat_ask", {"profile": profile, "text": f"테스트 메시지입니다 {stamp}"})
        _restore_foreground(focus_before)
        reply = (result.get("reply") or "").strip()
        if reply:
            set_stage("speaking", speaker=name, seconds=core.caption_speech_seconds(reply))
            speak(reply)
            clear_caption()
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
    stt_result = transcribe(audio)
    text = (stt_result.get("text") or "").strip()
    silent_log.log("info", "stt result", text=text, elapsed_ms=stt_result.get("elapsed_ms"))
    if not text:
        set_stage("uncertain", speaker=name)
        return {"ok": False, "error": "empty transcription", "stt": stt_result}
    # 인식 문구를 따로 띄우지 않고 대기 캡션 본문에 붙인다(오버레이가 곧바로 바뀌어 깜박이지 않게)
    set_stage("asking", speaker=name, text=text)
    # Muse 앱 UIA 경유는 느리고 포커스를 뺏으므로 agent-bridge 콘솔로 직접 묻는다
    chat = core.send_agent_chat(text)
    result = {"ok": True, "reply": chat.get("reply") or "", "model": chat.get("model")}
    reply = (result.get("reply") or "").strip()
    if reply:
        set_stage("speaking", speaker=name, text=text, seconds=core.caption_speech_seconds(reply))
        speak(reply)
        clear_caption()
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
    last_trigger = 0.0
    last_diag_at = 0.0
    last_detected_at = None
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=FRAME) as stream:
        reader = MicFrameReader(stream).start()
        try:
            while True:
                frame = reader.read_frame()
                if frame is None:  # 아직 새 프레임이 없으면 다음 차례에 다시 확인한다
                    continue
                pred = model.predict(frame[:, 0])
                score = max(pred.values())
                if score >= 0.1:  # 후보 점수는 판단할 때마다 남긴다
                    silent_log.log("debug", "wake score", score=round(float(score), 4))
                if time.time() - last_diag_at >= 5.0 or score >= 0.1:
                    last_diag_at = time.time()
                    _stage["last_score"] = round(float(score), 4)
                    _stage["threshold"] = args.threshold
                    _stage["last_detected_at"] = last_detected_at
                    _stage["model"] = args.model
                    _write_diagnostics()
                if score >= args.threshold and time.time() - last_trigger > args.cooldown:
                    last_trigger = time.time()
                    last_detected_at = last_trigger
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
                    except Exception:  # 비프는 없는 OS(테스트·리눅스)에서만 건너뛴다
                        pass
                    try:
                        result = trigger_voice(args.profile, args.dry_run, stream=reader, dummy_message=args.dummy_message)
                    except Exception as exc:  # 한 번의 실패로 리스너가 멈추지 않게 기록하고 계속
                        silent_log.log("error", "voice trigger failed", error=str(exc))
                        set_stage("error", speaker=speak_name(args.profile))
                        result = {"ok": False, "error": str(exc)}
                    finally:
                        core.write_voice_state("IDLE")
                    silent_log.log("info", "voice trigger result", result=str(result))
                    reader.drain()  # 대화 중 쌓인 프레임을 버리고 다음 호출어를 기다린다
                    model.reset()
        finally:
            reader.stop()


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
    parser.add_argument("--dummy-message", action="store_true",
                        help="Test mode: send a dummy message instead of speech recognition")
    args = parser.parse_args()
    if args.wav:
        return run_wav(args)
    return run_mic(args)


if __name__ == "__main__":
    raise SystemExit(main())
