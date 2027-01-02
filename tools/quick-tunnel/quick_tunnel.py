#!/usr/bin/env python3
"""Open a Cloudflare Quick Tunnel to a local folder, port, or webhook sink.

Usage:
    python quick_tunnel.py [path] [--port N] [--timeout MINUTES|all]

- path given: serve that file/folder over HTTP and tunnel to it.
- --port N: tunnel to an already running local service.
- neither: webhook sink that prints every request it receives.

The tunnel URL is random (https://<words>.trycloudflare.com) and dies
when this process exits. Anyone who knows the URL can reach it, so the
default lifetime is 60 minutes.

cloudflared is taken from PATH when present; otherwise the official
release binary is downloaded once into a per-user cache directory.
Telemetry: cloudflared has no opt-out switch for quick tunnels; auto
update is disabled with --no-autoupdate and no account is used.
"""
# silent-log-exception: CLI stdout prints the tunnel URL and log lines; the file log is written by log().

import argparse
import functools
import http.server
import os
import platform
import re
import shutil
import signal
import subprocess
import tarfile
import threading
import time
import urllib.request
from pathlib import Path

RELEASE_BASE = "https://github.com/cloudflare/cloudflared/releases/latest/download"
URL_RE = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")


def log(level, msg):
    print(f"level={level} msg={msg!r}", flush=True)
    try:
        log_path = Path(__file__).resolve().parent / "quick-tunnel.log"
        if log_path.exists() and log_path.stat().st_size > 1_000_000:
            log_path.replace(str(log_path) + ".1")
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(f"level={level} msg={msg!r}\n")
    except OSError:  # 파일 로그 쓰기 실패가 터널을 막지 않는다.
        pass


def cache_dir():
    return Path(__file__).resolve().parent / "state"


def release_asset():
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = "arm64" if machine in ("arm64", "aarch64") else "amd64"
    if system == "windows":
        return f"cloudflared-windows-{arch}.exe", "cloudflared.exe"
    if system == "darwin":
        return f"cloudflared-darwin-{arch}.tgz", "cloudflared"
    return f"cloudflared-linux-{arch}", "cloudflared"


def download_file(url, target, timeout=30):
    """Download url to target with an explicit per-read timeout.

    urlretrieve has no timeout option. Large binaries stream slowly, so this
    call site sets an explicit 30s limit instead of the 5s external default
    (device-and-setup.md section 5).
    """
    part = target.with_name(target.name + ".part")
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp, part.open("wb") as out:
            shutil.copyfileobj(resp, out)
        part.replace(target)
    finally:
        if part.exists():
            part.unlink()


def ensure_cloudflared():
    found = shutil.which("cloudflared")
    if found:
        return found
    asset, binary = release_asset()
    target = cache_dir() / binary
    if target.exists():
        return str(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    url = f"{RELEASE_BASE}/{asset}"
    log("info", f"downloading cloudflared from {url}")
    tmp = target.parent / asset
    download_file(url, tmp)
    if asset.endswith(".tgz"):
        with tarfile.open(tmp) as tar:
            tar.extract(binary, target.parent)
        tmp.unlink()
    else:
        tmp.rename(target)
    if os.name != "nt":
        target.chmod(0o755)
    return str(target)


class WebhookHandler(http.server.BaseHTTPRequestHandler):
    def _handle(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        print(f"--- {self.command} {self.path}", flush=True)
        for key, value in self.headers.items():
            print(f"{key}: {value}", flush=True)
        if body:
            print(body.decode("utf-8", "replace"), flush=True)
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"ok\n")

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _handle

    def log_message(self, *args):
        pass


class FileHandler(http.server.BaseHTTPRequestHandler):
    def __init__(self, *args, file=None, **kwargs):
        self.file = file
        super().__init__(*args, **kwargs)

    def do_GET(self):
        if self.path not in ("/", "/" + self.file.name):
            self.send_error(404)
            return
        data = self.file.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header(
            "Content-Disposition", f'attachment; filename="{self.file.name}"'
        )
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def start_local_server(path):
    if path is None:
        handler = WebhookHandler
        mode = "webhook sink"
    else:
        root = Path(path).expanduser().resolve()
        if not root.exists():
            raise SystemExit(f"path not found: {root}")
        if root.is_dir():
            handler = functools.partial(
                http.server.SimpleHTTPRequestHandler, directory=str(root)
            )
        else:
            handler = functools.partial(FileHandler, file=root)
        mode = f"serving {root}"
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1], mode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", help="file or folder to share")
    parser.add_argument("--port", type=int, help="existing local port to expose")
    parser.add_argument(
        "--timeout",
        default="60",
        help="auto-close after this many minutes, or 'all' for no limit (default 60)",
    )
    args = parser.parse_args()
    if args.path and args.port:
        parser.error("give either a path or --port, not both")
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error("--port must be 1-65535")
    if args.timeout == "all":
        timeout = None
    elif args.timeout.isdigit() and int(args.timeout) > 0:
        timeout = int(args.timeout) * 60
    else:
        parser.error("--timeout must be a positive number of minutes or 'all'")

    server = None
    if args.port:
        local_port, mode = args.port, f"existing service on port {args.port}"
    else:
        server, local_port, mode = start_local_server(args.path)

    cloudflared = ensure_cloudflared()
    proc = subprocess.Popen(
        [
            cloudflared,
            "tunnel",
            "--no-autoupdate",
            "--url",
            f"http://127.0.0.1:{local_port}",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    def stop(*_):
        proc.terminate()
        kill_timer = threading.Timer(5, proc.kill)
        kill_timer.daemon = True
        kill_timer.start()

    signal.signal(signal.SIGINT, stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, stop)
    if timeout:
        close_timer = threading.Timer(timeout, stop)
        close_timer.daemon = True
        close_timer.start()

    print(f"mode: {mode}", flush=True)
    print("WARNING: anyone who knows the URL can reach it.", flush=True)
    deadline = time.time() + 60
    url = None
    for line in proc.stdout:
        match = URL_RE.search(line)
        if match and not url:
            url = match.group(0)
            print(f"URL: {url}", flush=True)
            print(
                "auto-close: "
                + ("never" if timeout is None else f"{timeout // 60} minutes"),
                flush=True,
            )
        if not url and ("failed" in line or "ERR" in line):
            print(line.rstrip(), flush=True)
        if not url and time.time() > deadline:
            log("error", "tunnel URL did not appear within 60s")
            stop()
            break
    proc.wait()
    if server:
        server.shutdown()
        server.server_close()
    log("info", "tunnel closed")
    if not url:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
