# /// script
# requires-python = ">=3.10"
# dependencies = ["sherpa-onnx", "soundfile", "sounddevice", "numpy"]
# ///
"""Standalone Korean offline STT module using sherpa-onnx (SenseVoice int8).

wakeword.py(호출어 감지 전용)와 분리된 음성->텍스트 변환 전담 모듈.
모델 파일은 저장소에 포함하지 않고 .runtime/models/ 또는 지정 경로에 둔다.

사용법:
  uv run tools/silent-hub/control-chat-ui/stt.py --wav sample.wav
  uv run tools/silent-hub/control-chat-ui/stt.py --wav sample.wav --json
  uv run tools/silent-hub/control-chat-ui/stt.py --mic --seconds 5
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
_SILENT_LOG_DIR = HERE.parent.parent / "silent-log"
if str(_SILENT_LOG_DIR) not in sys.path:
    sys.path.insert(0, str(_SILENT_LOG_DIR))

try:
    import silent_log

    silent_log.configure(module="control-chat-ui/stt")
except ImportError:
    silent_log = None

DEFAULT_SAMPLE_RATE = 16000
DEFAULT_MODEL_DIR = HERE / ".runtime" / "models" / "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
DEFAULT_MODEL_FILE = "model.int8.onnx"
DEFAULT_TOKENS_FILE = "tokens.txt"
# 한 번의 전사에 넘기는 최대 오디오 길이(초). 비정상적으로 긴 입력이 디코더를 붙잡지 않게 자른다.
MAX_TRANSCRIBE_SECONDS = 60.0
# SenseVoice가 결과에 섞어 보내는 특수 토큰(예: <|ko|>, <|NEUTRAL|>)과 제어문자 정리.
_SPECIAL_TOKEN_RE = re.compile(r"<\|[^|]*\|>")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]+")
_WHITESPACE_RE = re.compile(r"\s+")


def _log(level: str, event: str, **fields: Any) -> None:
    if silent_log is None:
        return
    fn = getattr(silent_log, level, None)
    if callable(fn):
        fn(event, **fields)


def resolve_model_files(
    model_dir: str | os.PathLike[str] | None = None,
    model_file: str = DEFAULT_MODEL_FILE,
    tokens_file: str = DEFAULT_TOKENS_FILE,
) -> tuple[Path, Path]:
    """Return (model_path, tokens_path) and fail clearly if missing."""
    base = Path(model_dir) if model_dir else Path(os.environ.get("SILENT_STT_MODEL_DIR") or DEFAULT_MODEL_DIR)
    model_path = base / model_file
    tokens_path = base / tokens_file
    missing = [str(p) for p in (model_path, tokens_path) if not p.is_file()]
    if missing:
        raise FileNotFoundError(
            f"STT model files not found: {', '.join(missing)}. "
            "Set --model-dir or SILENT_STT_MODEL_DIR."
        )
    return model_path, tokens_path


def create_recognizer(
    model_dir: str | os.PathLike[str] | None = None,
    *,
    num_threads: int = 4,
    language: str = "ko",
    use_itn: bool = True,
    sherpa_module: Any = None,
) -> Any:
    """Create a sherpa-onnx SenseVoice OfflineRecognizer."""
    model_path, tokens_path = resolve_model_files(model_dir)
    if sherpa_module is None:
        try:
            import sherpa_onnx  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "sherpa-onnx is not installed. Run this script with `uv run` "
                "(tools/silent-hub/control-chat-ui/stt.py) so its dependencies are installed."
            ) from exc

        sherpa_module = sherpa_onnx

    try:
        recognizer = sherpa_module.OfflineRecognizer.from_sense_voice(
            model=str(model_path),
            tokens=str(tokens_path),
            num_threads=num_threads,
            language=language,
            use_itn=use_itn,
        )
    except Exception as exc:
        raise RuntimeError(f"failed to load STT model from {model_path}: {exc}") from exc
    _log("info", "stt_model_loaded", model=str(model_path), language=language, threads=num_threads)
    return recognizer


def normalize_transcript(text: Any) -> str:
    """Clean a raw recognizer transcript into one printable line.

    Removes SenseVoice special tokens such as ``<|ko|>``, folds control
    characters and repeated whitespace into single spaces, and trims edges.
    """
    value = "" if text is None else str(text)
    value = _SPECIAL_TOKEN_RE.sub(" ", value)
    value = _CONTROL_RE.sub(" ", value)
    return _WHITESPACE_RE.sub(" ", value).strip()


def has_meaningful_text(text: Any) -> bool:
    """True when the transcript has at least one letter or digit.

    Punctuation-only or symbol-only recognizer output ("...", "!!") is ambient
    noise, not an utterance, so callers treat it as empty.
    """
    return any(ch.isalnum() for ch in str(text or ""))


def normalize_audio_samples(samples: Any, sample_rate: int) -> tuple[list[float], int]:
    """Convert mono/stereo numeric samples into mono float32-compatible list."""
    if sample_rate <= 0:
        raise ValueError(f"sample_rate must be positive, got {sample_rate}")
    # Handle numpy arrays without requiring numpy at import time.
    if hasattr(samples, "ndim"):
        if samples.ndim == 2:
            samples = samples.mean(axis=1)
        elif samples.ndim != 1:
            raise ValueError(f"Expected 1D or 2D audio array, got ndim={samples.ndim}")
        return [float(x) for x in samples.tolist()], int(sample_rate)
    if isinstance(samples, (list, tuple)):
        if not samples:
            return [], int(sample_rate)
        first = samples[0]
        if isinstance(first, (list, tuple)):
            mono = [sum(float(ch) for ch in frame) / len(frame) for frame in samples]
            return mono, int(sample_rate)
        return [float(x) for x in samples], int(sample_rate)
    raise TypeError(f"Unsupported audio samples type: {type(samples).__name__}")


def transcribe_samples(recognizer: Any, samples: Any, sample_rate: int) -> dict[str, Any]:
    """Run offline STT on in-memory audio samples."""
    mono, sr = normalize_audio_samples(samples, sample_rate)
    if not mono:
        return {"text": "", "elapsed_ms": 0, "sample_rate": sr, "samples": 0}
    truncated = False
    max_samples = int(sr * MAX_TRANSCRIBE_SECONDS)
    if len(mono) > max_samples:
        _log("warn", "stt_audio_truncated", sample_rate=sr, samples=len(mono), max_samples=max_samples)
        mono = mono[:max_samples]
        truncated = True
    t0 = time.perf_counter()
    stream = recognizer.create_stream()
    stream.accept_waveform(sr, mono)
    recognizer.decode_stream(stream)
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    raw_text = getattr(stream.result, "text", "") or ""
    text = normalize_transcript(raw_text)
    if not has_meaningful_text(text):
        if text:
            _log("info", "stt_noise_filtered", chars=len(text), sample_rate=sr)
        text = ""
    _log("info", "stt_transcribed", elapsed_ms=elapsed_ms, chars=len(text), sample_rate=sr)
    result: dict[str, Any] = {
        "text": text,
        "elapsed_ms": elapsed_ms,
        "sample_rate": sr,
        "samples": len(mono),
    }
    if truncated:
        result["truncated"] = True
    return result


def transcribe_wav(
    recognizer: Any,
    wav_path: str | os.PathLike[str],
    *,
    sf_module: Any = None,
) -> dict[str, Any]:
    """Read a WAV file and transcribe it."""
    path = Path(wav_path)
    if not path.is_file():
        raise FileNotFoundError(f"WAV file not found: {path}")
    if sf_module is None:
        import soundfile  # type: ignore[import-not-found]

        sf_module = soundfile
    samples, sample_rate = sf_module.read(str(path), dtype="float32")
    result = transcribe_samples(recognizer, samples, int(sample_rate))
    result["wav"] = str(path)
    return result


def record_mic(seconds: float, sample_rate: int = DEFAULT_SAMPLE_RATE, *, sd_module: Any = None) -> tuple[Any, int]:
    """Record fixed-duration mono audio from default microphone."""
    if seconds <= 0:
        raise ValueError(f"seconds must be positive, got {seconds}")
    if sd_module is None:
        import sounddevice  # type: ignore[import-not-found]

        sd_module = sounddevice
    frames = int(seconds * sample_rate)
    audio = sd_module.rec(frames, samplerate=sample_rate, channels=1, dtype="float32")
    sd_module.wait()
    return audio, sample_rate


def _emit(result: dict[str, Any], as_json: bool) -> None:
    if as_json:
        sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    else:
        sys.stdout.write(result.get("text", "") + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Korean offline STT via sherpa-onnx (SenseVoice int8)")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--wav", help="Path to WAV file")
    src.add_argument("--mic", action="store_true", help="Record from default microphone")
    parser.add_argument("--seconds", type=float, default=5.0, help="Recording duration for --mic (default: 5.0)")
    parser.add_argument("--sample-rate", type=int, default=DEFAULT_SAMPLE_RATE, help="Mic sample rate (default: 16000)")
    parser.add_argument("--model-dir", default=None, help="Directory containing model.int8.onnx and tokens.txt")
    parser.add_argument("--language", default="ko", help="Language hint (default: ko)")
    parser.add_argument("--threads", type=int, default=4, help="Inference threads (default: 4)")
    parser.add_argument("--no-itn", action="store_true", help="Disable inverse text normalization")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args(argv)
    if args.mic and args.seconds <= 0:
        parser.error("--seconds must be positive")
    if args.sample_rate <= 0:
        parser.error("--sample-rate must be positive")
    if args.threads <= 0:
        parser.error("--threads must be positive")

    recognizer = create_recognizer(
        args.model_dir,
        num_threads=args.threads,
        language=args.language,
        use_itn=not args.no_itn,
    )
    if args.wav:
        result = transcribe_wav(recognizer, args.wav)
    else:
        audio, sr = record_mic(args.seconds, args.sample_rate)
        result = transcribe_samples(recognizer, audio, sr)
    _emit(result, as_json=args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
