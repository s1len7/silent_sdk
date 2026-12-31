# Lightweight CLI entrypoint over tools/silent-tray/core.py.
# silent-log-exception: CLI stdout JSON/text output
# Python standard library only. Works across Windows (full control) and
# Linux/macOS (config/port/SSH status inspection).
import argparse
import json
import os
import sys

import core
import term_image


def _format_services(status):
    lines = []
    for svc in status["services"]:
        if svc["alive"] and (svc["port"] <= 0 or svc["portOk"]):
            mark = "OK  "
        elif svc["alive"]:
            mark = "WARN"
        elif svc["expectedOff"]:
            mark = "OFF "
        else:
            mark = "DOWN"
        port_info = f":{svc['port']}" if svc["port"] > 0 else "-"
        task_info = svc["taskState"] or "-"
        lines.append(f"[{mark}] {svc['name']} ({port_info}, task={task_info})")
    return "\n".join(lines)


def _format_ssh(ssh):
    header = f"SSH status: {ssh['state']}"
    if ssh.get("ageSeconds") is not None:
        header += f" (age={ssh['ageSeconds']}s)"
    lines = [header]
    for dev in ssh.get("devices", []):
        mark = "OK  " if dev["ok"] else "DOWN"
        detail = f"{dev['ms']}ms" if dev["ok"] else (dev["error"] or "error")
        lines.append(f"[{mark}] {dev['name']} ({detail})")
    return "\n".join(lines)


def _format_voice_status(info):
    lines = ["voice backend: %s (allowed: %s)" % (info["backend"], ", ".join(info["allowed"]))]
    for backend in info["backends"]:
        mark = "*" if backend["active"] else " "
        state = "configured" if backend["configured"] else "not-configured"
        state += ", running" if backend["running"] else ", down"
        lines.append("[%s] %s (service=%s, %s)" % (
            mark, backend["name"], backend["service"] or "-", state))
    return "\n".join(lines)


def _format_theme(info):
    lines = ["tui theme: %s (available: %s)" % (info["theme"], ", ".join(info["themes"]))]
    label = (info.get("palette") or {}).get("label")
    if label:
        lines.append("label: %s" % label)
    return "\n".join(lines)


def build_parser():
    parser = argparse.ArgumentParser(
        description="CLI frontend for tools/silent-tray/core.py")
    parser.add_argument(
        "--version", action="version",
        version=f"silent-tray {core.get_version()['label']}")
    parser.add_argument(
        "--config", default=core.DEFAULT_CONFIG_PATH,
        help="Path to tray-config.json")
    parser.add_argument(
        "--json", action="store_true",
        help="Emit JSON output")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("version", help="Show git-based CalVer version")
    p_upd = sub.add_parser("check-update", help="Compare running version with local/origin")
    p_upd.add_argument("--fetch", action="store_true", help="Run git fetch origin main first")
    p_upd.add_argument("--running-commit", default=None, help="Override running short commit")
    p_pair = sub.add_parser("pair", help="Print phone pairing URLs (Tailscale/LAN)")
    p_pair.add_argument("--port", type=int, default=None, help="monitor-server port (default: tray-config monitorPort)")
    p_pair.add_argument("--token-file", default=None, help="Path to monitor-token.txt")
    p_pair.add_argument("--hide-token", action="store_true", help="Omit ?t=<token> query parameter")
    sub.add_parser("status", help="Show watched service statuses")
    sub.add_parser("ssh", help="Show VM SSH heartbeat status")
    sub.add_parser("voice-ensure", help="Ensure only active voice.backend runs")
    p_vs = sub.add_parser("voice-status", help="Show active voice backend and per-backend state")
    p_vs.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                      help="Emit JSON output")
    p_vsw = sub.add_parser("voice-switch", help="Switch voice backend (builtin|glassist)")
    p_vsw.add_argument("backend", help="target voice backend (builtin or glassist)")
    p_vsw.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                       help="Emit JSON output")
    p_th = sub.add_parser("theme", help="Show active TUI/web theme and available themes")
    p_th.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                      help="Emit JSON output")
    p_ths = sub.add_parser("theme-set", help="Switch TUI/web theme (crt-green|ega|codec)")
    p_ths.add_argument("theme", help="target theme name (crt-green, ega, or codec)")
    p_ths.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                       help="Emit JSON output")
    p_img = sub.add_parser("image-preview", help="Preview an image in the terminal")
    p_img.add_argument("path", nargs="?", help="Image file (PNG/JPEG)")
    p_img.add_argument(
        "--protocol", default=term_image.AUTO_PROTOCOL,
        choices=(term_image.AUTO_PROTOCOL,) + term_image.PROTOCOLS,
        help="Rendering protocol (default: auto)")
    p_img.add_argument(
        "--cols", type=int, default=term_image.DEFAULT_MAX_COLS,
        help="Maximum width in terminal cells (default: %d)" % term_image.DEFAULT_MAX_COLS)
    p_img.add_argument(
        "--rows", type=int, default=term_image.DEFAULT_MAX_ROWS,
        help="Maximum height in terminal cells (default: %d)" % term_image.DEFAULT_MAX_ROWS)
    p_img.add_argument(
        "--detect", action="store_true",
        help="Print the auto-detected protocol and exit")
    sub.add_parser("detect-protocol", help="Print the auto-detected terminal image protocol")
    p_start = sub.add_parser("start", help="Start a watched service by name")
    p_start.add_argument("name")
    p_stop = sub.add_parser("stop", help="Stop a watched service by name")
    p_stop.add_argument("name")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    config_path = os.path.abspath(args.config)
    base_dir = os.path.dirname(config_path)

    if args.command == "version":
        info = core.get_version()
        if args.json:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        else:
            print(f"silent-tray {info['label']}")
        return 0

    if args.command == "check-update":
        res = core.check_update(fetch=args.fetch, running_commit=args.running_commit)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            state = "UPDATE AVAILABLE" if res["update_available"] else "UP TO DATE"
            print(f"{state}: running={res['running']['label']} local={res['local']['label']} remote={res['remote']['label']}")
            if res["fetch_error"]:
                print(f"fetch_error={res['fetch_error']}", file=sys.stderr)
        return 0

    if args.command == "pair":
        token = None
        if not args.hide_token:
            tok_path = args.token_file or os.path.join(base_dir, "monitor-token.txt")
            if os.path.isfile(tok_path):
                with open(tok_path, encoding="utf-8") as fh:
                    token = fh.read().strip() or None
        args.port = args.port or core.MONITOR_PORT
        urls = core.get_pair_urls(port=args.port, token=token)
        if args.json:
            print(json.dumps({"port": args.port, "has_token": bool(token), "urls": urls}, ensure_ascii=False, indent=2))
        else:
            if not urls:
                print("No Tailscale or LAN IP detected.")
                return 1
            for item in urls:
                print(f"[{item['kind']}] {item['url']}")
        return 0

    if args.command == "status":
        status = core.build_status(
            config_path, force=True, base_dir=base_dir, include_overview=False)
        if args.json:
            print(json.dumps(status, ensure_ascii=False, indent=2))
        else:
            print(_format_services(status))
        return 0

    if args.command == "voice-ensure":
        res = core.ensure_voice_backend(config_path)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"voice={res['backend']} service={res.get('service') or '-'} action={res['action']} stopped={', '.join(res.get('stopped') or []) or '-'}")
        return 0

    if args.command == "voice-status":
        try:
            info = core.get_voice_status(config_path)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        else:
            print(_format_voice_status(info))
        return 0

    if args.command == "voice-switch":
        target = str(args.backend or "").strip().lower()
        if target not in core.VOICE_BACKENDS:
            print("error: unsupported voice backend: %r (expected one of %s)"
                  % (args.backend, core.VOICE_BACKENDS), file=sys.stderr)
            return 2
        try:
            res = core.switch_voice_backend(config_path, target)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        except Exception as exc:
            print(f"error: voice switch failed: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"voice backend switched: {res['backend']}")
            print("stopped: %s" % (", ".join(res["stopped"]) or "-"))
            print("started: %s" % (res["started"] or "-"))
        return 0

    if args.command == "theme":
        active = core.get_tui_theme(config_path=config_path, base_dir=base_dir)
        info = {"theme": active, "themes": list(core.THEME_NAMES),
                "palette": core.get_theme_palette(active)}
        if args.json:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        else:
            print(_format_theme(info))
        return 0

    if args.command == "theme-set":
        try:
            active = core.set_tui_theme(args.theme, config_path=config_path, base_dir=base_dir)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        except Exception as exc:
            print(f"error: theme save failed: {exc}", file=sys.stderr)
            return 1
        info = {"ok": True, "theme": active, "themes": list(core.THEME_NAMES),
                "palette": core.get_theme_palette(active)}
        if args.json:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        else:
            print(f"theme switched: {active}")
            print("available: %s" % ", ".join(info["themes"]))
        return 0

    if args.command == "detect-protocol" or (args.command == "image-preview" and args.detect):
        protocol = term_image.detect_protocol()
        if args.json:
            print(json.dumps({"protocol": protocol}, ensure_ascii=False, indent=2))
        else:
            print(protocol)
        return 0

    if args.command == "image-preview":
        if not args.path:
            print("error: image path is required (or use --detect)", file=sys.stderr)
            return 2
        try:
            rendered = term_image.render_image(
                args.path, protocol=args.protocol, max_cols=args.cols, max_rows=args.rows)
        except FileNotFoundError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        term_image.write_rendered(rendered)
        return 0

    if args.command == "ssh":
        ssh = core.read_ssh_status(config_path, base_dir=base_dir)
        if args.json:
            print(json.dumps(ssh, ensure_ascii=False, indent=2))
        else:
            print(_format_ssh(ssh))
        return 0

    svc = core.find_service(config_path, args.name)
    if svc is None:
        print(f"service not found: {args.name}", file=sys.stderr)
        return 1

    if args.command == "start":
        result = core.start_service(svc)
        if args.json:
            print(json.dumps({"name": svc["name"], "result": result}, ensure_ascii=False))
        else:
            print(f"{svc['name']}: {result}")
        return 0

    if args.command == "stop":
        pids = core.stop_service(config_path, svc)
        if args.json:
            print(json.dumps({"name": svc["name"], "stopped_pids": pids}, ensure_ascii=False))
        else:
            print(f"{svc['name']}: stopped pids={pids}")
        return 0

    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        print(f"[fatal] {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
