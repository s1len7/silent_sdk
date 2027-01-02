"""TUI 공용 busy/loading UX 헬퍼(이슈 #209 Batch 0).

기존 run_bg/pending과 별개로, 사용자 키 입력으로 시작하는 긴 작업(음성 전환·
매크로 실행·M11 파일 조회/작업 등)을 배경 스레드에서 실행하고 진행 중에는
상태줄에 Braille 스피너 문구를 즉시 보여 준다(80ms 프레임, 3초 뒤 경과 초).
작업은 key별로 중복 실행을 막고 skip을 silent-log에 남기며, 끝나면
`{metric}_ms`와 결과를 기록한다. 실패는 core.record_error/clear_error 정본을
쓴다. Batch 2에서 새 동작만 이 헬퍼로 옮기고 기존 호출부는 그대로 둔다.
"""
from __future__ import annotations

import re
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
SILENT_LOG_DIR = HERE.parent / "silent-log"
if str(SILENT_LOG_DIR) not in sys.path:
    sys.path.insert(0, str(SILENT_LOG_DIR))

import core  # noqa: E402
import silent_log  # noqa: E402
from tui_style import SPINNER_FRAMES  # noqa: E402

BUSY_FRAME_SECONDS = 0.08   # 스피너 프레임 갱신(첫 실행 로딩 화면과 같은 80ms)
BUSY_SLOW_SECONDS = 3.0     # 3초를 넘기면 상태줄 문구에 경과 초를 덧붙인다
BUSY_LOG_NAME = "tui-events.log"
_log_configured_path = None


def _metric_name(name):
    """작업 이름을 logfmt 키(`*_ms`)에 쓸 ASCII 식별자로 바꾼다."""
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", str(name or "")).strip("_")
    return cleaned or "busy"


def format_busy_text(label, frame=0, elapsed=0.0):
    """`⠋ {label}…` 문구를 만든다. 3초를 넘기면 `(Ns)`를 붙인다."""
    spin = SPINNER_FRAMES[int(frame) % len(SPINNER_FRAMES)]
    text = f"{spin} {label}…"
    if elapsed >= BUSY_SLOW_SECONDS:
        text += f" ({int(elapsed)}s)"
    return text


def busy_done_text(done):
    """drain() 결과 하나를 상태줄 완료/실패 문구로 바꾼다."""
    label = done.get("label") or done.get("key") or ""
    if done.get("ok"):
        return f"{label} 완료"
    return f"{label} 실패: {done.get('error') or ''}".rstrip()


def configure_log(path=None):
    """TUI 프로세스의 silent-log 파일 기록을 켠다(화면을 덮지 않게 콘솔 출력은 끈다)."""
    global _log_configured_path
    target = Path(path) if path is not None else core._runtime_tmp_dir() / "logs" / BUSY_LOG_NAME
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError:  # 로그 디렉터리를 못 만들어도 작업은 계속한다
        return None
    silent_log.configure(module="silent-hub", file=str(target), console=False)
    _log_configured_path = str(target)
    return _log_configured_path


class BusyTracker:
    """TUI 상태줄 busy 스피너·중복 가드·완료 큐를 관리하는 공용 헬퍼."""

    def __init__(self, *, clock=time.monotonic, logger=None, log_path=None):
        self._clock = clock
        self._logger = logger
        self._log_path = log_path
        self._lock = threading.Lock()
        self._tasks = {}
        self._done = []
        self._frame = 0
        self._last_frame_at = None

    @property
    def active(self):
        with self._lock:
            return bool(self._tasks)

    def is_busy(self, key=None):
        with self._lock:
            return bool(self._tasks) if key is None else key in self._tasks

    def _log(self, level, msg, **fields):
        try:
            if self._logger is not None:
                self._logger(level, msg, fields)
                return
            configure_log(self._log_path)
            silent_log.log(level, msg, **fields)
        except Exception:  # 로그 실패는 화면 작업을 막지 않는다
            pass

    def status_text(self, now=None):
        """진행 중인 작업의 상태줄 문구. 진행 중인 작업이 없으면 빈 문자열."""
        now = self._clock() if now is None else now
        with self._lock:
            if not self._tasks:
                return ""
            if self._last_frame_at is None:
                self._last_frame_at = now
            elif now - self._last_frame_at >= BUSY_FRAME_SECONDS:
                self._frame += 1
                self._last_frame_at = now
            first = next(iter(self._tasks.values()))
            elapsed = max(0.0, now - first["started"])
            frame = self._frame
            count = len(self._tasks)
        text = format_busy_text(first["label"], frame, elapsed)
        if count > 1:
            text += f" +{count - 1}"
        return text

    def run_busy(self, label, fn, *, key=None, metric=None):
        """fn을 배경 스레드에서 실행한다.

        같은 key가 이미 진행 중이면 skip 로그만 남기고 False를 돌려준다.
        성공적으로 시작했으면 True.
        """
        name = key or label
        with self._lock:
            if name in self._tasks:
                skip = True
                task = None
            else:
                skip = False
                task = {
                    "key": name,
                    "label": label,
                    "started": self._clock(),
                }
                self._tasks[name] = task
        if skip:
            self._log("info", "tui-busy-skip", key=name, reason="already-running")
            return False
        metric_key = _metric_name(metric or name)

        def work():
            result = None
            error = None
            try:
                result = fn()
            except Exception as err:  # 작업 실패는 오류 정본에 남기고 완료 결과로 돌려준다
                error = core.record_error(name, err)
            else:
                core.clear_error(name)
            elapsed_ms = int(round(max(0.0, self._clock() - task["started"]) * 1000))
            done = {
                "key": name,
                "label": label,
                "ok": error is None,
                "result": result,
                "error": error,
                "elapsed_ms": elapsed_ms,
            }
            with self._lock:
                self._tasks.pop(name, None)
                self._done.append(done)
            fields = {"key": name, "ok": int(error is None), "total_ms": elapsed_ms}
            if f"{metric_key}_ms" != "total_ms":
                fields[f"{metric_key}_ms"] = elapsed_ms
            self._log("info", "tui-busy-done", **fields)

        try:
            threading.Thread(target=work, daemon=True).start()
        except Exception as err:  # 스레드 시작 실패도 같은 실패 결과로 남긴다
            summary = core.record_error(name, err)
            with self._lock:
                self._tasks.pop(name, None)
                self._done.append({"key": name, "label": label, "ok": False, "result": None,
                                   "error": summary, "elapsed_ms": 0})
            return False
        return True

    def drain(self):
        """완료된 작업 결과 목록을 꺼내 돌려준다."""
        with self._lock:
            done, self._done = self._done, []
        return done
