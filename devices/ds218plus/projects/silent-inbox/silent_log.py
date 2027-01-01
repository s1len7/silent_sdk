"""silent_sdk 공통 로그 라이브러리 (Python).

원본: https://github.com/s1len7/silent_sdk/blob/main/tools/silent-log/silent_log.py
버전: 2027.01.01.1
다른 프로그램에서는 이 파일 하나를 복사해 쓴다. 규격은
docs/architecture/setup-log-format.md를 따른다: 파일 원본은 logfmt 한 줄,
콘솔은 `YYYY-MM-DD HH:MM:SS.mmm [<app>][<module>] <msg>` 형식이다.
"""

import datetime as dt
import json
import os
import re
import socket
import sys
import time

_LEVELS = {"debug": 10, "info": 20, "warn": 30, "error": 40}
_KEY_RE = re.compile(r"^[A-Za-z0-9_]+$")
# 탭·개행·CR 말고 다른 제어문자는 지운다 (터미널 이스케이프 오염 방지).
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_config = {
    "app": os.environ.get("SILENT_LOG_APP") or "silent_sdk",
    "module": "",
    "file": None,
    "console": True,
    "min_level": "debug",
}


def configure(app=None, module=None, file=None, console=None, min_level=None):
    """앱 이름·모듈·로그 파일·콘솔 출력·최소 수준을 설정한다. file="-"이면 logfmt 줄을 표준 출력으로 내고, file=""이면 파일 기록을 끈다. 콘솔 표시는 표준 오류로 나간다."""
    if app is not None:
        _config["app"] = app
    if module is not None:
        _config["module"] = module
    if file is not None:
        _config["file"] = file
    if console is not None:
        _config["console"] = console
    if min_level is not None:
        if min_level not in _LEVELS:
            raise ValueError(f"unknown log level: {min_level}")
        _config["min_level"] = min_level


def escape(value):
    """logfmt 값 이스케이프. bash·PowerShell 구현과 같은 결과를 낸다."""
    if value is None:
        return '""'
    if not isinstance(value, (str, int, float, bool)):
        value = json.dumps(value, ensure_ascii=False)
    v = _CONTROL_RE.sub("", str(value))
    if v == "" or any(c in v for c in ' \t\r\n="\\'):
        v = (v.replace("\\", "\\\\").replace('"', '\\"')
              .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t"))
        return f'"{v}"'
    return v


def _timestamp():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def format_line(level, msg, fields=None, module=None):
    """logfmt 한 줄을 만든다. 필드 순서는 ts·level·msg·host·module 뒤 선택 필드다."""
    parts = [f"ts={_timestamp()}", f"level={level}", f"msg={escape(msg)}",
             f"host={escape(socket.gethostname().lower() or 'unknown')}"]
    if module is None:
        module = _config["module"]
    if module:
        parts.append(f"module={escape(module)}")
    for key, value in (fields or {}).items():
        if value is None or key in ("ts", "level", "msg", "host", "module"):
            continue
        if _KEY_RE.match(key):
            parts.append(f"{key}={escape(value)}")
    return " ".join(parts)


def log(level, msg, **fields):
    """로그 한 줄을 콘솔과 파일(설정한 경우)에 남긴다."""
    if level not in _LEVELS:
        raise ValueError(f"unknown log level: {level}")
    if _LEVELS[level] < _LEVELS[_config["min_level"]]:
        return
    if _config["console"]:
        now = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        clean = _CONTROL_RE.sub("", str(msg).replace("\r", " ").replace("\n", " "))
        module = _config["module"]
        tag = f"[{_config['app']}][{module}]" if module else f"[{_config['app']}]"
        print(f"{now} {tag} {clean}", file=sys.stderr, flush=True)
    if _config["file"] == "-":
        print(format_line(level, msg, fields), flush=True)
    elif _config["file"]:
        try:
            rotate_if_needed(_config["file"])
            with open(_config["file"], "a", encoding="utf-8") as fh:
                fh.write(format_line(level, msg, fields) + "\n")
        except OSError:
            pass  # 로그 파일 실패가 본 작업을 죽이지 않는다.


MAX_LOG_BYTES = 1_000_000
LOG_KEEP = 3
LOG_KEEP_DAYS = 14
_SECONDS_PER_DAY = 24 * 60 * 60


def prune_rotated(path, keep=LOG_KEEP, keep_days=LOG_KEEP_DAYS, now=None):
    """회전본(path.1 ~ path.<keep>) 중 keep_days일이 지난 파일을 지운다."""
    if keep_days <= 0:
        return 0
    cutoff = (time.time() if now is None else now) - keep_days * _SECONDS_PER_DAY
    removed = 0
    for index in range(1, keep + 1):
        rotated = f"{path}.{index}"
        try:
            if os.path.getmtime(rotated) < cutoff:
                os.remove(rotated)
                removed += 1
        except OSError:
            continue  # 없는 파일이나 동시 삭제 경합은 다음 기록 때 다시 확인한다.
    return removed


def rotate_if_needed(path, max_bytes=MAX_LOG_BYTES, keep=LOG_KEEP, keep_days=LOG_KEEP_DAYS):
    prune_rotated(path, keep=keep, keep_days=keep_days)
    try:
        if os.path.getsize(path) < max_bytes:
            return False
    except OSError:
        return False
    try:
        for index in range(keep - 1, 0, -1):
            src = f"{path}.{index}"
            if os.path.exists(src):
                os.replace(src, f"{path}.{index + 1}")
        os.replace(path, f"{path}.1")
        return True
    except OSError:
        return False


class LogfmtFormatter:
    """표준 logging 레코드를 logfmt 한 줄로 바꾸는 포매터.

    logging.Formatter 자리에 넣어 쓴다. 모듈 이름은 logger 이름의
    마지막 조각을 쓰고, 예외 정보는 error 필드로 남긴다.
    """

    def format(self, record):
        if record.levelno >= 40:
            level = "error"
        elif record.levelno >= 30:
            level = "warn"
        elif record.levelno >= 20:
            level = "info"
        else:
            level = "debug"
        fields = {}
        if record.exc_info and record.exc_info[1] is not None:
            fields["error"] = f"{type(record.exc_info[1]).__name__}: {record.exc_info[1]}"
        module = record.name.rsplit(".", 1)[-1]
        return format_line(level, record.getMessage(), fields, module=module)
