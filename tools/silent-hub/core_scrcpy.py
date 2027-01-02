# scrcpy 폰 연결 공용 코어 — connect-scrcpy.ps1(-ListOnly)/connect-scrcpy.sh(--list)의
# JSON 목록을 파싱하고, 검증된 시리얼로만 연결 명령을 만든다(shell=False).
# TUI(tui.py)와 웹(monitor-server.py·web/tui_page.py)이 모두 이 모듈 하나를 쓴다.
# core.py가 모든 공개/비공개 이름을 그대로 재수출한다.
# silent-log-exception: 오류는 반환값(message/error)으로 돌려주고 print를 쓰지 않는다
import glob
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from core_config import _error_summary

LIST_CACHE_SECONDS = 5.0
LIST_TIMEOUT_SECONDS = 15
CONNECT_TIMEOUT_SECONDS = 120
DETAIL_TIMEOUT_SECONDS = 2.5
DETAIL_CACHE_SECONDS = 30.0
CREATE_NO_WINDOW = 0x08000000  # Windows pythonw에서 콘솔 창을 띄우지 않는다

# 시리얼/시리얼 조각 토큰: 영문·숫자·`.`·`_`·`:`·`-`만 허용한다.
# 공백·따옴표·셸 메타문자(`; & | $ ` 등)·쉼표·선행 하이픈(옵션 위장)을 막는다.
SERIAL_RE = re.compile(r"^[A-Za-z0-9._:][A-Za-z0-9._:-]*$")
SERIAL_MAX_LEN = 128
MAX_SERIALS = 64
# 무선 디버깅 페어링: 대상 host:port와 6자리 숫자 코드. 코드는 상태·메시지·로그에 남기지 않는다.
PAIR_TARGET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*:\d{1,5}$")
PAIR_CODE_RE = re.compile(r"^\d{6}$")
PAIR_TIMEOUT_SECONDS = 30
# 마지막으로 성공한 무선 페어링 대상(host:port)만 두는 런타임 상태 파일(repo tmp/, 코드 없음)
PAIR_STATE_FILENAME = "scrcpy-pair.json"
TAILSCALE_STATUS_TIMEOUT_SECONDS = 3.0


class ScrcpyError(Exception):
    """scrcpy 명령 준비·시리얼 검증 실패."""


def _core():
    """core 진입점(facade)을 호출 시점에 읽는다 — core.HERE 패치와 순환 import를 피한다."""
    import core  # noqa: PLC0415
    return core


def scrcpy_dir(base_dir=None):
    root = Path(base_dir) if base_dir else _core().HERE
    return Path(root) / "scrcpy"


def validate_serial(serial):
    """시리얼 토큰 하나를 검증한다. 허용 문자 밖이면 ScrcpyError."""
    if not isinstance(serial, str) or not serial or len(serial) > SERIAL_MAX_LEN:
        raise ScrcpyError(f"invalid serial: {serial!r}")
    if not SERIAL_RE.fullmatch(serial):
        raise ScrcpyError(f"invalid serial: {serial!r}")
    return serial


def validate_serials(serials):
    """시리얼 목록(문자열 하나 또는 나열)을 검증·중복 제거해 돌려준다."""
    if serials is None:
        return []
    if isinstance(serials, str):
        serials = [serials]
    elif isinstance(serials, (dict, bytes, bytearray)):
        # 매핑·바이트열은 시리얼 목록이 아니다(딕셔너리는 키가 시리얼로 통과해 버린다).
        raise ScrcpyError(f"invalid serial: {serials!r}")
    else:
        try:
            serials = list(serials)
        except TypeError:
            # 반복 불가능한 값도 예외를 흘리지 않고 같은 ScrcpyError로 거절한다.
            raise ScrcpyError(f"invalid serial: {serials!r}") from None
    out = []
    for serial in serials:
        value = validate_serial(serial)
        if value not in out:
            out.append(value)
    if len(out) > MAX_SERIALS:
        raise ScrcpyError("too many serials")
    return out


def validate_pair_target(target):
    """`host:port` 페어링 대상을 검증한다. 형식이 틀리면 ScrcpyError."""
    text = str(target or "").strip()
    if not PAIR_TARGET_RE.fullmatch(text):
        raise ScrcpyError("페어링 주소 형식이 올바르지 않습니다 (host:port).")
    try:
        port = int(text.rsplit(":", 1)[1])
    except ValueError:
        raise ScrcpyError("페어링 주소 형식이 올바르지 않습니다 (host:port).") from None
    if not 1 <= port <= 65535:
        raise ScrcpyError("페어링 포트는 1~65535여야 합니다.")
    return text


def validate_pair_code(code):
    """6자리 숫자 페어링 코드를 검증한다. 코드 값 자체는 오류 메시지에 넣지 않는다."""
    text = str(code or "").strip()
    if not PAIR_CODE_RE.fullmatch(text):
        raise ScrcpyError("페어링 코드는 6자리 숫자여야 합니다.")
    return text


def _mask_pair_code(text, code):
    """출력·오류 메시지에 페어링 코드가 섞여 나오면 가린다."""
    out = str(text or "")
    if code:
        out = out.replace(str(code), "***")
    return out


def pair_state_path(base_dir=None):
    """마지막 성공 페어링 대상(host:port)을 저장하는 상태 파일 경로(tmp/scrcpy-pair.json)."""
    if base_dir:
        return Path(base_dir) / "tmp" / PAIR_STATE_FILENAME
    return Path(_core()._runtime_tmp_dir()) / PAIR_STATE_FILENAME


def load_last_pair_target(path=None, base_dir=None):
    """마지막으로 성공한 페어링 대상(host:port)을 읽는다. 없거나 형식이 틀리면 빈 문자열.

    상태 파일에는 host:port만 둔다 — 6자리 페어링 코드는 저장·반환하지 않는다.
    """
    state_path = Path(path) if path else pair_state_path(base_dir)
    try:
        with open(state_path, encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return ""
    value = data.get("lastPairTarget") if isinstance(data, dict) else None
    try:
        return validate_pair_target(value)
    except ScrcpyError:
        return ""


def save_last_pair_target(target, path=None, base_dir=None):
    """성공한 페어링 대상(host:port)만 작은 상태 파일에 원자적으로 저장한다. 코드는 받지 않는다."""
    safe_target = validate_pair_target(target)
    state_path = Path(path) if path else pair_state_path(base_dir)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_suffix(state_path.suffix + ".tmp")
    payload = {"lastPairTarget": safe_target}
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, state_path)
    return safe_target


def build_pair_command(target, code, adb=None, which=None):
    """`adb pair <host>:<port> <code>` argv(shell=False). 코드는 argv로만 전달한다."""
    safe_target = validate_pair_target(target)
    safe_code = validate_pair_code(code)
    exe = adb or _find_adb(which)
    if not exe:
        raise ScrcpyError("adb를 찾을 수 없습니다. Android platform-tools를 설치하고 PATH에 추가하세요.")
    return [str(exe), "pair", safe_target, safe_code]


def pair_device(target, code, *, runner=None, adb=None, which=None, timeout=PAIR_TIMEOUT_SECONDS,
                record=True):
    """`adb pair`를 실행한다. 반환 {ok, message, target}.

    페어링 코드는 메시지·오류·상태·파일 어디에도 남기지 않고, adb 출력에 섞여 나오면 가린다.
    성공하면 코드 없이 마지막 성공 대상(host:port)만 상태 파일에 기록한다(record=False면 생략).
    """
    try:
        safe_target = validate_pair_target(target)
        safe_code = validate_pair_code(code)
        argv = build_pair_command(safe_target, safe_code, adb=adb, which=which)
    except ScrcpyError as exc:
        return {"ok": False, "message": str(exc), "target": str(target or "")[:120]}
    try:
        proc = _run(argv, runner=runner, timeout=timeout)
    except FileNotFoundError:
        return {"ok": False, "message": "adb를 찾을 수 없습니다.", "target": safe_target}
    except subprocess.TimeoutExpired:
        return {"ok": False, "message": "페어링 시간이 초과되었습니다.", "target": safe_target}
    except OSError as exc:
        return {"ok": False, "target": safe_target,
                "message": _mask_pair_code(f"adb를 실행할 수 없습니다: {exc}", safe_code)}
    out = _mask_pair_code(getattr(proc, "stdout", "") or "", safe_code)
    err = _mask_pair_code(getattr(proc, "stderr", "") or "", safe_code)
    code = getattr(proc, "returncode", 1)
    low = (out + "\n" + err).lower()
    if code == 0 and "failed" not in low and "error" not in low:
        warning = ""
        if record:
            try:
                save_last_pair_target(safe_target)
            except OSError as exc:  # 상태 파일 저장 실패가 페어링 결과를 바꾸지 않지만 경고로 남긴다
                warning = _mask_pair_code(
                    f"페어링 대상 저장 실패: {_error_summary(exc)}", safe_code)
        result = {"ok": True, "message": f"페어링됨: {safe_target}", "target": safe_target}
        if warning:
            result["warning"] = warning
        return result
    lines = [ln.strip() for ln in (err or out).replace("\r", "\n").split("\n") if ln.strip()]
    detail = lines[0][:200] if lines else f"adb pair 실패 (exit {code})"
    return {"ok": False, "message": detail[:240], "target": safe_target}


def _is_cgnat_ipv4(value):
    """Tailscale(CGNAT 100.64.0.0/10) IPv4인지 본다. secret-ok: CGNAT 범위"""
    parts = str(value or "").strip().split(".")
    if len(parts) != 4 or not all(part.isdigit() for part in parts):
        return False
    nums = [int(part) for part in parts]
    if any(num > 255 for num in nums):
        return False
    return nums[0] == 100 and 64 <= nums[1] <= 127


def parse_tailscale_ip(text):
    """`ip addr`·`ifconfig` 출력에서 Tailscale(CGNAT 100.64.0.0/10) IPv4 주소를 찾는다. secret-ok: CGNAT 범위"""
    for match in re.finditer(r"\binet\s+(?:addr:)?(\d{1,3}(?:\.\d{1,3}){3})", str(text or "")):
        parts = [int(p) for p in match.group(1).split(".")]
        if any(p > 255 for p in parts):
            continue
        if parts[0] == 100 and 64 <= parts[1] <= 127:
            return match.group(1)
    return None


def parse_tailscale_peers(text):
    """`tailscale status --json` 출력에서 Peer 목록 [{hostName, dnsName, ips}]을 꺼낸다.

    ips에는 CGNAT(100.64.0.0/10) IPv4만 남긴다(secret-ok: CGNAT 범위). 해석할 수 없으면 빈 목록(예외 없음).
    """
    raw = text
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", "replace")
    if isinstance(raw, str):
        raw = raw.lstrip("\ufeff").strip()
        if not raw:
            return []
        try:
            raw = json.loads(raw)
        except ValueError:
            return []
    if not isinstance(raw, dict):
        return []
    peers = raw.get("Peer") if raw.get("Peer") is not None else raw.get("Peers")
    if isinstance(peers, dict):
        rows = list(peers.values())
    elif isinstance(peers, list):
        rows = peers
    else:
        rows = []
    out = []
    for peer in rows:
        if not isinstance(peer, dict):
            continue
        host = str(peer.get("HostName") or "").strip()
        dns = str(peer.get("DNSName") or "").strip().rstrip(".")
        raw_ips = peer.get("TailscaleIPs")
        if isinstance(raw_ips, str):
            raw_ips = [raw_ips]
        if not isinstance(raw_ips, (list, tuple)):
            raw_ips = []
        ips = []
        for ip in raw_ips:
            value = str(ip or "").strip()
            if _is_cgnat_ipv4(value) and value not in ips:
                ips.append(value)
        if host or dns or ips:
            out.append({"hostName": host, "dnsName": dns, "ips": ips})
    return out


def _normalize_device_name(value):
    """기기명 비교용 정규화: 소문자 영숫자만 남긴다(`Galaxy S23` ↔ `galaxy-s23`)."""
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


def match_tailscale_peer_ip(peers, device_names):
    """기기명 후보를 Peer의 HostName·DNSName과 정규화 비교해 Tailscale IPv4를 찾는다.

    peers에는 parse_tailscale_peers() 결과나 status JSON 원문을 넘긴다. 미매칭·빈 후보는 None.
    """
    if isinstance(peers, (str, bytes, bytearray, dict)):
        peers = parse_tailscale_peers(peers)
    if isinstance(device_names, str):
        device_names = [device_names]
    wanted = {_normalize_device_name(name) for name in (device_names or [])}
    wanted.discard("")
    if not wanted:
        return None
    for peer in peers or []:
        if not isinstance(peer, dict):
            continue
        names = {_normalize_device_name(peer.get("hostName"))}
        dns = str(peer.get("dnsName") or "").strip().rstrip(".")
        if dns:
            names.add(_normalize_device_name(dns.split(".", 1)[0]))
            names.add(_normalize_device_name(dns))
        names.discard("")
        if names & wanted:
            for ip in peer.get("ips") or []:
                if _is_cgnat_ipv4(ip):
                    return str(ip).strip()
    return None


def _tailscale_status_text(*, runner=None, which=None, timeout=TAILSCALE_STATUS_TIMEOUT_SECONDS):
    """`tailscale status --json` 출력을 읽는다. 미설치·실패·타임아웃은 None."""
    lookup = which or shutil.which
    exe = lookup("tailscale") or (lookup("tailscale.exe") if os.name == "nt" else None)
    if not exe:
        return None
    try:
        proc = _run([exe, "status", "--json"], runner=runner, timeout=timeout)
    except Exception:  # 미설치·타임아웃·실행 실패는 Tailscale IP 없음으로 폴백
        return None
    if getattr(proc, "returncode", 1) != 0:
        return None
    return getattr(proc, "stdout", "") or ""


def _device_name_candidates(shell, device_name=None):
    """기기명 후보(인자·Android 설정 기기명·제품 모델명)를 모은다."""
    names = []

    def add(value):
        text = str(value or "").strip()
        if text and text.lower() not in ("null", "unknown") and text not in names:
            names.append(text)

    add(device_name)
    add(shell("settings", "get", "global", "device_name"))
    add(shell("getprop", "ro.product.model"))
    return names


def build_command(serials=None, list_only=False, *, base_dir=None, platform=None, which=None):
    """scrcpy 스크립트 argv를 만든다. 셸 문자열은 만들지 않는다(shell=False 전용).

    Windows: pwsh(있으면) 또는 powershell + connect-scrcpy.ps1 (-ListOnly / -Serial a,b)
    POSIX:   connect-scrcpy.sh (--list / --serial a,b)
    """
    plat = platform or ("win32" if os.name == "nt" else "posix")
    clean = validate_serials(serials)
    folder = scrcpy_dir(base_dir)
    if plat == "win32":
        lookup = which or shutil.which
        exe = lookup("pwsh") or lookup("powershell") or lookup("powershell.exe")
        if not exe:
            raise ScrcpyError("PowerShell(pwsh 또는 powershell)을 찾을 수 없습니다.")
        script = folder / "connect-scrcpy.ps1"
        argv = [exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                "-File", str(script)]
        if list_only:
            argv.append("-ListOnly")
        if clean:
            argv.extend(["-Serial", ",".join(clean)])
        return argv
    script = folder / "connect-scrcpy.sh"
    argv = [str(script)]
    if list_only:
        argv.append("--list")
    if clean:
        argv.extend(["--serial", ",".join(clean)])
    return argv


def _friendly_error(text, returncode=None):
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    low = raw.lower()
    if "adb not found" in low or "adb or scrcpy not found" in low:
        return ("adb를 찾을 수 없습니다. Android platform-tools를 설치하고 PATH에 추가하세요 "
                "(Windows: setup-scrcpy.ps1, macOS: brew install android-platform-tools, "
                "Debian/Ubuntu: sudo apt install adb).")
    noise = ("at line:", "categoryinfo", "fullyqualifiederrorid", "~~~", "+ ")
    lines = [ln.strip() for ln in raw.split("\n")]
    candidates = []
    for line in lines:
        if not line:
            continue
        low_line = line.lower()
        if low_line.startswith(noise) or line.startswith("~~~") or line.startswith("+ "):
            continue
        # PowerShell 7 prints the throw location first and puts the real
        # message on a later "| message" line. Skip the location header
        # (script.ps1:275) and the "Line |" block markers so the caller
        # sees the reason instead of a file:line reference.
        if line.lower() == "line |":
            continue
        if re.fullmatch(r"(?:exception:\s*)?(?:[A-Za-z]:)?[^\s]*\.ps1:\d+", line, re.IGNORECASE):
            continue
        if re.match(r"^\d+\s*\|", line):
            continue
        if line.startswith("|"):
            pipe_text = line[1:].strip()
            if pipe_text and set(pipe_text) != {"~"}:
                candidates.append(pipe_text)
            continue
        # Windows PowerShell 5.1 prints "C:\\...\\script.ps1 : message".
        match = re.match(r"^[^\s]*\.ps1\s*:\s*(.+)$", line, re.IGNORECASE)
        if match:
            line = match.group(1).strip()
        if low_line.startswith("exception:"):
            line = line.split(":", 1)[1].strip()
        if not line:
            continue
        candidates.append(line)
    if candidates:
        return candidates[0][:240]
    return f"scrcpy 스크립트 실행 실패 (exit {returncode})"


def parse_device_list(text):
    """스크립트가 출력한 JSON 배열을 정규화된 장치 목록으로 바꾼다.

    각 항목: {serial, kind, address, adbTarget, connected}. 허용 문자 밖의
    시리얼 항목은 연결 대상으로 쓰지 않도록 건너뛴다.
    """
    raw = str(text or "").lstrip("\ufeff").strip()
    if not raw:
        raise ScrcpyError("폰 목록 응답이 비어 있습니다.")
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise ScrcpyError(f"폰 목록 JSON을 해석할 수 없습니다: {exc}")
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        raise ScrcpyError("폰 목록 응답이 JSON 배열이 아닙니다.")
    devices = []
    seen = set()
    for row in data:
        if not isinstance(row, dict):
            raise ScrcpyError("폰 목록 항목이 객체가 아닙니다.")
        try:
            serial = validate_serial(row.get("serial"))
        except ScrcpyError:
            continue
        if serial in seen:
            continue
        seen.add(serial)
        kind = str(row.get("kind") or "").strip().lower()
        if kind not in ("wireless", "usb"):
            kind = "usb"
        address = str(row.get("address") or serial)[:240]
        default_target = serial if kind == "usb" else serial + "._adb-tls-connect._tcp"
        adb_target = str(row.get("adbTarget") or default_target)[:240]
        devices.append({
            "serial": serial,
            "kind": kind,
            "address": address,
            "adbTarget": adb_target,
            "connected": bool(row.get("connected")),
            "scrcpyRunning": bool(row.get("scrcpyRunning")),
        })
    return devices


def _run(argv, runner=None, timeout=LIST_TIMEOUT_SECONDS):
    run = runner or subprocess.run
    kwargs = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
        "shell": False,
    }
    if os.name == "nt":
        kwargs["creationflags"] = CREATE_NO_WINDOW  # 0x08000000 headless: 콘솔 창 없음
    return run(argv, **kwargs)


def _find_adb(which=None):
    """adb 실행 파일 경로를 찾는다(PATH 우선, Windows는 winget platform-tools도 본다)."""
    lookup = which or shutil.which
    exe = lookup("adb") or lookup("adb.exe")
    if exe:
        return exe
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA") or ""
        if local:
            pattern = os.path.join(local, "Microsoft", "WinGet", "Packages",
                                   "Google.PlatformTools_*", "platform-tools", "adb.exe")
            try:
                matches = sorted(glob.glob(pattern), key=os.path.getmtime, reverse=True)
            except OSError:  # winget platform-tools 경로가 없거나 읽을 수 없으면 PATH 결과만 쓴다
                matches = []
            if matches:
                return matches[0]
    return None


def parse_api_level(text):
    """`getprop ro.build.version.sdk` 출력에서 Android API 레벨을 꺼낸다."""
    raw = str(text or "").strip()
    for line in raw.splitlines():
        line = line.strip()
        if re.fullmatch(r"\d{1,3}", line):
            value = int(line)
            if 1 <= value <= 999:
                return value
    match = re.search(r"(?i)ro\.build\.version\.sdk\s*[=:]\s*(\d{1,3})", raw)
    if match:
        value = int(match.group(1))
        if 1 <= value <= 999:
            return value
    return None


def parse_battery_level(text):
    """`dumpsys battery`(또는 `cmd battery get level`) 출력에서 배터리 %를 꺼낸다."""
    raw = str(text or "")
    match = re.search(r"(?im)^\s*level:\s*(\d{1,3})\s*$", raw)
    if not match:
        match = re.search(
            r"(?im)^\s*(?:battery\s*level|capacity)\s*[:=]\s*(\d{1,3})\s*%?\s*$", raw)
    if not match:
        match = re.fullmatch(r"\s*(\d{1,3})\s*%?\s*", raw)
    if not match:
        return None
    value = int(match.group(1))
    return value if 0 <= value <= 100 else None


def read_device_details(target, *, runner=None, adb=None, which=None,
                        timeout=DETAIL_TIMEOUT_SECONDS, device_name=None,
                        tailscale_status=None, tailscale_runner=None):
    """연결된 폰의 Android API 버전과 배터리 %를 adb로 읽는다.

    connect-scrcpy가 쓰는 `getprop ro.build.version.sdk`와 `dumpsys battery`를
    그대로 재사용한다. Tailscale IPv4는 `ip -4 addr show`의 CGNAT 주소를 먼저 쓰고,
    그 출력이 막혔거나 주소가 없으면 기기명과 `tailscale status --json` peer 목록
    (HostName·DNSName)을 맞춰 찾는다(미매칭은 None). 읽기 실패·타임아웃은 예외로
    올리지 않고 None으로 폴백한다. tailscale_status는 테스트용 fixture 주입이다.
    """
    details = {"api": None, "battery": None, "tailscaleIp": None}
    try:
        safe_target = validate_serial(target)
    except ScrcpyError:
        return details
    exe = adb or _find_adb(which)
    if not exe:
        return details

    def shell(*args):
        try:
            proc = _run([exe, "-s", safe_target, "shell", *args],
                        runner=runner, timeout=timeout)
        except Exception:  # 타임아웃·실행 실패는 폰 정보 없음으로 폴백
            return ""
        if getattr(proc, "returncode", 1) != 0:
            return ""
        return getattr(proc, "stdout", "") or ""

    details["api"] = parse_api_level(shell("getprop", "ro.build.version.sdk"))
    details["battery"] = parse_battery_level(shell("dumpsys", "battery"))
    details["tailscaleIp"] = parse_tailscale_ip(shell("ip", "-4", "addr", "show"))
    if details["tailscaleIp"] is None:
        # adb ip 출력이 막혔거나 CGNAT 주소가 없을 때만 Tailscale peer 목록을 본다.
        status_text = tailscale_status
        if status_text is None:
            status_text = _tailscale_status_text(runner=tailscale_runner, which=which)
        peers = parse_tailscale_peers(status_text)
        if peers:
            names = _device_name_candidates(shell, device_name)
            details["tailscaleIp"] = match_tailscale_peer_ip(peers, names)
    return details


def list_devices(serials=None, *, runner=None, base_dir=None, platform=None,
                 which=None, timeout=LIST_TIMEOUT_SECONDS):
    """폰 목록을 조회한다. 예외 대신 {ok, devices, error}를 돌려준다."""
    try:
        argv = build_command(serials=serials, list_only=True, base_dir=base_dir,
                             platform=platform, which=which)
    except ScrcpyError as exc:
        return {"ok": False, "devices": [], "error": str(exc)}
    try:
        proc = _run(argv, runner=runner, timeout=timeout)
    except FileNotFoundError:
        return {"ok": False, "devices": [],
                "error": "scrcpy 연결 스크립트를 찾을 수 없습니다: " + str(argv[-1] if argv else "")}
    except subprocess.TimeoutExpired:
        return {"ok": False, "devices": [], "error": "폰 목록 조회 시간이 초과되었습니다."}
    except OSError as exc:
        return {"ok": False, "devices": [], "error": f"scrcpy 스크립트를 실행할 수 없습니다: {exc}"}
    out = getattr(proc, "stdout", "") or ""
    err = getattr(proc, "stderr", "") or ""
    if getattr(proc, "returncode", 1) != 0:
        return {"ok": False, "devices": [], "error": _friendly_error(err or out, proc.returncode)}
    try:
        devices = parse_device_list(out)
    except ScrcpyError as exc:
        return {"ok": False, "devices": [], "error": str(exc)}
    return {"ok": True, "devices": devices, "error": ""}


def connect_devices(serials=None, *, runner=None, base_dir=None, platform=None,
                    which=None, timeout=CONNECT_TIMEOUT_SECONDS):
    """검증한 시리얼(또는 전체)로 scrcpy 연결 스크립트를 실행한다."""
    try:
        clean = validate_serials(serials)
        argv = build_command(serials=clean, list_only=False, base_dir=base_dir,
                             platform=platform, which=which)
    except ScrcpyError as exc:
        return {"ok": False, "serials": [], "message": str(exc), "error": str(exc)}
    try:
        proc = _run(argv, runner=runner, timeout=timeout)
    except FileNotFoundError:
        msg = "scrcpy 연결 스크립트를 찾을 수 없습니다."
        return {"ok": False, "serials": clean, "message": msg, "error": msg}
    except subprocess.TimeoutExpired:
        msg = "폰 연결 시간이 초과되었습니다."
        return {"ok": False, "serials": clean, "message": msg, "error": msg}
    except OSError as exc:
        msg = f"scrcpy 스크립트를 실행할 수 없습니다: {exc}"
        return {"ok": False, "serials": clean, "message": msg, "error": msg}
    out = getattr(proc, "stdout", "") or ""
    err = getattr(proc, "stderr", "") or ""
    if getattr(proc, "returncode", 1) != 0:
        msg = _friendly_error(err or out, proc.returncode)
        return {"ok": False, "serials": clean, "message": msg, "error": msg}
    lines = [ln.strip() for ln in out.replace("\r", "\n").split("\n") if ln.strip()]
    if lines:
        msg = lines[-1][-240:]
    elif clean:
        msg = f"{len(clean)}대 연결 요청 완료"
    else:
        msg = "전체 연결 요청 완료"
    return {"ok": True, "serials": clean, "message": msg}


# --- TUI·웹 공용 캐시: 프레임 요청은 캐시만 읽고, 오래되면 배경에서 갱신한다 ---
_cache_lock = threading.Lock()
_list_cache = {"at": 0.0, "data": None, "refreshing": False}
_detail_cache = {}
_connect = {"running": False, "message": "", "serials": [], "at": 0.0, "ok": None}
# 무선 디버깅 페어링 상태. 페어링 코드는 저장하지 않는다(대상·진행 여부·결과 메시지만).
_pair = {"running": False, "message": "", "ok": None, "target": "", "at": 0.0, "warning": ""}


def _copy_list(data):
    if not data:
        return {"ok": True, "devices": [], "error": "", "loading": True}
    out = dict(data)
    out["devices"] = [dict(d) for d in data.get("devices") or []]
    out["loading"] = False
    return out


def _store_list(result):
    with _cache_lock:
        _list_cache["data"] = result
        _list_cache["at"] = time.monotonic()
        _list_cache["refreshing"] = False
        return _copy_list(result)


def _apply_connect_state(result):
    """TUI 목록 사본에 마지막 연결 시도 실패 여부를 붙인다.

    JSON의 connected는 adb가 폰을 붙잡고 있다는 뜻일 뿐 scrcpy 창이
    살아 있다는 뜻이 아니다. scrcpyRunning(실제 scrcpy 프로세스)과
    connectFailed(마지막 연결 시도 실패)를 따로 실어 표시부가
    "연결됨"을 거짓으로 보여 주지 않게 한다.
    """
    if not result:
        return result
    devices = result.get("devices") or []
    if not devices:
        return result
    with _cache_lock:
        failed = (not _connect.get("running")) and _connect.get("ok") is False
        serials = list(_connect.get("serials") or [])
    for dev in devices:
        if not isinstance(dev, dict):
            continue
        dev["scrcpyRunning"] = bool(dev.get("scrcpyRunning"))
        dev["connectFailed"] = bool(failed and (not serials or dev.get("serial") in serials))
    return result


def device_details(target, *, runner=None, adb=None, which=None,
                   timeout=DETAIL_TIMEOUT_SECONDS, device_name=None,
                   tailscale_status=None, tailscale_runner=None):
    """`read_device_details`에 짧은 캐시를 씌운다(같은 대상 30초 재사용)."""
    key = str(target or "")
    now = time.monotonic()
    with _cache_lock:
        hit = _detail_cache.get(key)
        if hit and now - hit["at"] < DETAIL_CACHE_SECONDS:
            return dict(hit["data"])
    data = read_device_details(key, runner=runner, adb=adb, which=which, timeout=timeout,
                               device_name=device_name, tailscale_status=tailscale_status,
                               tailscale_runner=tailscale_runner)
    with _cache_lock:
        _detail_cache[key] = {"at": time.monotonic(), "data": dict(data)}
    return dict(data)


def enrich_devices(result, *, runner=None, adb=None, which=None,
                   timeout=DETAIL_TIMEOUT_SECONDS):
    """폰 목록 사본에 배터리 %·Android API를 채운다. 연결 안 된 폰은 건너뛴다."""
    if not isinstance(result, dict):
        return result
    for dev in result.get("devices") or []:
        if not isinstance(dev, dict):
            continue
        dev.setdefault("api", None)
        dev.setdefault("battery", None)
        dev.setdefault("tailscaleIp", None)
        if not (dev.get("connected") or dev.get("scrcpyRunning")):
            continue
        target = str(dev.get("adbTarget") or dev.get("serial") or "")
        device_name = str(dev.get("name") or dev.get("model") or "").strip() or None
        details = device_details(target, runner=runner, adb=adb, which=which, timeout=timeout,
                                 device_name=device_name)
        dev["api"] = details.get("api")
        dev["battery"] = details.get("battery")
        dev["tailscaleIp"] = details.get("tailscaleIp")
    return result


def _with_details(result, *, runner=None, detail_runner=None, which=None):
    # 목록 러너만 주입한 테스트에서는 실제 adb를 호출하지 않는다.
    if runner is not None and detail_runner is None:
        return result
    return enrich_devices(result, runner=detail_runner, which=which)


def cached_list(force=False, *, runner=None, detail_runner=None, base_dir=None,
                platform=None, which=None):
    """캐시된 폰 목록. force=True면 지금 동기 조회, 아니면 오래됐을 때만 배경 갱신."""
    kw = {"runner": runner, "base_dir": base_dir, "platform": platform, "which": which}
    if force:
        try:
            result = list_devices(**kw)
        except Exception as exc:  # 목록 조회 실패는 화면에 오류로 보여 준다
            result = {"ok": False, "devices": [], "error": str(exc)}
        result = _with_details(result, runner=runner, detail_runner=detail_runner, which=which)
        return _apply_connect_state(_store_list(result))
    now = time.monotonic()
    with _cache_lock:
        data = _list_cache["data"]
        stale = data is None or (now - _list_cache["at"] >= LIST_CACHE_SECONDS)
        spawn = stale and not _list_cache["refreshing"]
        if spawn:
            _list_cache["refreshing"] = True
        out = _copy_list(data)
    if spawn:
        def work():
            try:
                result = list_devices(**kw)
            except Exception as exc:
                result = {"ok": False, "devices": [], "error": str(exc)}
            result = _with_details(result, runner=runner, detail_runner=detail_runner, which=which)
            _store_list(result)
        threading.Thread(target=work, daemon=True).start()
    return _apply_connect_state(out)


def refresh_async(*, runner=None, detail_runner=None, base_dir=None, platform=None, which=None):
    """폰 목록을 배경에서 강제로 다시 조회한다. 이미 갱신 중이면 False."""
    with _cache_lock:
        if _list_cache["refreshing"]:
            return False
        _list_cache["refreshing"] = True
    kw = {"runner": runner, "base_dir": base_dir, "platform": platform, "which": which}
    def work():
        try:
            result = list_devices(**kw)
        except Exception as exc:
            result = {"ok": False, "devices": [], "error": str(exc)}
        result = _with_details(result, runner=runner, detail_runner=detail_runner, which=which)
        _store_list(result)
    threading.Thread(target=work, daemon=True).start()
    return True


def start_connect(serials=None, *, runner=None, base_dir=None, platform=None, which=None):
    """배경에서 폰을 연결한다. 연결이 끝나면 목록 캐시도 새로 고친다.

    반환: (시작 여부, 안내 문구). 시리얼이 잘못되면 실행하지 않고 사유를 돌려준다.
    """
    try:
        clean = validate_serials(serials)
    except ScrcpyError as exc:
        return False, str(exc)
    with _cache_lock:
        if _connect["running"]:
            return False, "이미 연결 중입니다"
        _connect["running"] = True
        _connect["message"] = "연결 중..."
        _connect["serials"] = list(clean)
    kw = {"runner": runner, "base_dir": base_dir, "platform": platform, "which": which}
    def work():
        try:
            result = connect_devices(clean or None, **kw)
            ok = bool(result.get("ok"))
            msg = result.get("message") or ("연결 요청 완료" if ok else "연결 실패")
        except Exception as exc:
            ok = False
            msg = f"연결 실패: {exc}"
        with _cache_lock:
            _connect["running"] = False
            _connect["message"] = msg
            _connect["ok"] = ok
            _connect["at"] = time.monotonic()
        refresh_async()
    threading.Thread(target=work, daemon=True).start()
    return True, "연결 중..."


def connect_status():
    """마지막 연결 작업 상태(진행 중 여부·안내 문구·대상 시리얼) 복사본."""
    with _cache_lock:
        return {"running": _connect["running"], "message": _connect["message"],
                "serials": list(_connect["serials"]), "ok": _connect.get("ok")}


def start_pair(target, code, *, runner=None, adb=None, which=None, timeout=PAIR_TIMEOUT_SECONDS):
    """배경에서 `adb pair`를 실행한다. 반환 (시작 여부, 안내 문구).

    페어링 코드는 상태·메시지·로그에 남기지 않는다(검증·실행 중에만 메모리에서 쓴다).
    """
    try:
        safe_target = validate_pair_target(target)
        safe_code = validate_pair_code(code)
    except ScrcpyError as exc:
        return False, str(exc)
    with _cache_lock:
        if _pair["running"]:
            return False, "이미 페어링 중입니다"
        _pair.update({"running": True, "message": "페어링 중...", "ok": None,
                      "target": safe_target, "at": time.monotonic(), "warning": ""})

    def work():
        res = pair_device(safe_target, safe_code, runner=runner, adb=adb, which=which, timeout=timeout)
        with _cache_lock:
            _pair.update({"running": False, "message": res.get("message") or "",
                          "ok": bool(res.get("ok")), "at": time.monotonic(),
                          "warning": str(res.get("warning") or "")})
        if res.get("ok"):
            refresh_async()

    threading.Thread(target=work, daemon=True).start()
    return True, "페어링 중..."


def pair_status():
    """마지막 페어링 작업 상태 복사본(진행 여부·안내 문구·대상·성공 여부). 코드 없음."""
    with _cache_lock:
        return {"running": _pair["running"], "message": _pair["message"],
                "ok": _pair.get("ok"), "target": _pair["target"],
                "warning": _pair.get("warning") or ""}


def _reset_cache():
    """테스트용 캐시 초기화."""
    with _cache_lock:
        _list_cache.update({"at": 0.0, "data": None, "refreshing": False})
        _detail_cache.clear()
        _connect.update({"running": False, "message": "", "serials": [], "at": 0.0, "ok": None})
        _pair.update({"running": False, "message": "", "ok": None, "target": "", "at": 0.0,
                      "warning": ""})
