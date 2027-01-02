#!/usr/bin/env python3
"""Check Oracle A1 capacity and send transition alerts."""

import argparse
import base64
import datetime as dt
import email.utils
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

import silent_log


DEFAULT_STATE = pathlib.Path.home() / ".a1-capacity-state.json"
STATE_FIELDS = {
    "last_status": None,
    "last_alert_ts": None,
    "consecutive_errors": 0,
    "stopped_reason": None,
}


silent_log.configure(module="a1-capacity-alert", console=False, file="-")
log = silent_log.log


def read_state(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        value = {}
    except (OSError, json.JSONDecodeError):
        log("warn", "State file unreadable; starting with defaults")
        value = {}
    return {**STATE_FIELDS, **{key: value.get(key, default)
                               for key, default in STATE_FIELDS.items()}}


def write_state(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(state, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def metadata(path):
    base = os.environ.get("OCI_METADATA_BASE_URL", "http://169.254.169.254/opc/v2")
    endpoint = f"{base}/{path}" if path.startswith("identity/") else f"{base}/instance/{path}"
    request = urllib.request.Request(
        endpoint, headers={"Authorization": "Bearer Oracle"})
    with urllib.request.urlopen(request, timeout=3) as response:
        return response.read().decode("utf-8").strip()


def settings():
    try:
        raw = json.loads(metadata(""))
        return {"region": raw.get("canonicalRegionName") or raw["region"],
                "availability_domain": raw["availabilityDomain"],
                "compartment_id": raw["compartmentId"]}
    except (OSError, urllib.error.URLError, KeyError, ValueError, json.JSONDecodeError):
        raise RuntimeError("Instance metadata unavailable or incomplete")


def signing_string(method, url, headers, include_body=False, include_host=True):
    parsed = urllib.parse.urlsplit(url)
    request_target = parsed.path or "/"
    if parsed.query:
        request_target += f"?{parsed.query}"
    names = ["date", "(request-target)"]
    if include_host:
        names.append("host")
    if include_body:
        names.extend(("content-length", "content-type", "x-content-sha256"))
    values = {**headers, "(request-target)": f"{method.lower()} {request_target}"}
    return "\n".join(f"{name}: {values[name]}" for name in names), names


class OciApi:
    def __init__(self, config):
        self.region = config["region"]

    @staticmethod
    def _openssl(args, input_data=None):
        return subprocess.run(args, input=input_data, check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout

    def _signed_request(self, method, url, key_path, key_id, body=None,
                        include_host=True):
        parsed = urllib.parse.urlsplit(url)
        headers = {"date": email.utils.formatdate(usegmt=True), "host": parsed.netloc}
        if body is not None:
            headers.update({
                "content-length": str(len(body)),
                "content-type": "application/json",
                "x-content-sha256": base64.b64encode(hashlib.sha256(body).digest()).decode("ascii"),
            })
        value, names = signing_string(method, url, headers, body is not None, include_host)
        signature = self._openssl(
            ["openssl", "dgst", "-sha256", "-sign", str(key_path)],
            value.encode("ascii"))
        headers["Authorization"] = (
            f'Signature version="1",keyId="{key_id}",algorithm="rsa-sha256",'
            f'headers="{" ".join(names)}",'
            f'signature="{base64.b64encode(signature).decode("ascii")}"')
        request = urllib.request.Request(url, data=body, headers=headers, method=method)
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8")), response.headers

    def request(self, method, path, body=None):
        certificate = metadata("identity/cert.pem")
        private_key = metadata("identity/key.pem")
        intermediate = metadata("identity/intermediate.pem")
        with tempfile.TemporaryDirectory() as directory:
            directory = pathlib.Path(directory)
            certificate_path = directory / "certificate.pem"
            certificate_path.write_text(certificate, encoding="ascii")
            os.chmod(certificate_path, 0o600)
            certificate_key_path = directory / "certificate-key.pem"
            certificate_key_path.write_text(private_key, encoding="ascii")
            os.chmod(certificate_key_path, 0o600)

            subject = self._openssl([
                "openssl", "x509", "-in", str(certificate_path), "-noout", "-subject"
            ]).decode("utf-8")
            tenant_match = re.search(r"opc-tenant:(ocid1\.tenancy\.[^,\s/]+)", subject)
            if not tenant_match:
                raise RuntimeError("Instance certificate does not contain a tenancy OCID")
            tenancy_id = tenant_match.group(1)
            fingerprint_text = self._openssl([
                "openssl", "x509", "-in", str(certificate_path),
                "-noout", "-fingerprint", "-sha1"
            ]).decode("ascii").strip().split("=", 1)[-1]
            fingerprint = fingerprint_text.replace(":", "").upper()
            fingerprint = ":".join(fingerprint[index:index + 2]
                                    for index in range(0, len(fingerprint), 2))

            session_key_path = directory / "session-key.pem"
            self._openssl([
                "openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt",
                "rsa_keygen_bits:2048", "-out", str(session_key_path)
            ])
            os.chmod(session_key_path, 0o600)
            public_key = self._openssl([
                "openssl", "pkey", "-in", str(session_key_path), "-pubout"
            ]).decode("ascii").strip()
            token_payload = json.dumps({
                "certificate": certificate.strip(),
                "publicKey": public_key,
                "intermediateCertificates": [intermediate.strip()],
            }, separators=(",", ":")).encode("utf-8")
            auth_url = f"https://auth.{self.region}.oraclecloud.com/v1/x509"
            token_response, _ = self._signed_request(
                "POST", auth_url, certificate_key_path,
                f"{tenancy_id}/fed-x509/{fingerprint}", token_payload, include_host=False)
            token = token_response["token"]
            api_url = f"https://iaas.{self.region}.oraclecloud.com{path}"
            return self._signed_request(
                method, api_url, session_key_path, f"ST${token}", body)

    def existing_a1(self, config):
        page = None
        while True:
            params = {"compartmentId": config["compartment_id"],
                      "availabilityDomain": config["availability_domain"], "limit": 1000}
            if page:
                params["page"] = page
            path = f"/20160918/instances?{urllib.parse.urlencode(params)}"
            instances, headers = self.request("GET", path)
            for instance in instances:
                if instance["shape"] == "VM.Standard.A1.Flex" and instance["lifecycleState"] != "TERMINATED":
                    return True
            page = headers.get("opc-next-page")
            if not page:
                return False

    def capacity(self, config):
        details = {
            "compartmentId": config["compartment_id"],
            "availabilityDomain": config["availability_domain"],
            "shapeAvailabilities": [{
                "instanceShape": "VM.Standard.A1.Flex",
                "instanceShapeConfig": {"ocpus": 2, "memoryInGBs": 12},
            }],
        }
        response, _ = self.request(
            "POST", "/20160918/computeCapacityReports",
            json.dumps(details, separators=(",", ":")).encode("utf-8"))
        shape = response["shapeAvailabilities"][0]
        return shape["availabilityStatus"], shape.get("availableCount")


def telegram_credentials():
    bridge_dir = pathlib.Path(__file__).resolve().parents[4] / "tools" / "silent-hub" / "agent-bridge" / "telegram"
    token_path = os.environ.get("TELEGRAM_ENV_FILE", str(pathlib.Path.home() / ".telegram-notify"))
    if bridge_dir.is_dir():
        sys.path.insert(0, str(bridge_dir))
        try:
            import telegram_bridge  # type: ignore
            cfg = telegram_bridge.load_config(env_file=token_path)
            if cfg["token"] and cfg["chat_id"]:
                return cfg["token"], cfg["chat_id"]
        except Exception as exc:
            log("warn", "Telegram bridge credential load failed; falling back to env/file",
                error_type=type(exc).__name__)
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        try:
            values = {}
            for line in pathlib.Path(token_path).read_text(encoding="utf-8").splitlines():
                key, separator, value = line.partition("=")
                if separator:
                    values[key.strip()] = value.strip()
            token = token or values.get("TELEGRAM_BOT_TOKEN")
            chat_id = chat_id or values.get("TELEGRAM_CHAT_ID")
        except OSError as exc:
            log("warn", "Telegram env file read failed", error_type=type(exc).__name__)
    if not token or not chat_id:
        raise RuntimeError("Telegram credentials are not configured")
    return token, chat_id


def send_alert(message):
    token, chat_id = telegram_credentials()
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=urllib.parse.urlencode({"chat_id": chat_id, "text": message}).encode(),
        method="POST")
    with urllib.request.urlopen(request, timeout=10) as response:
        if response.status >= 400:
            raise RuntimeError("Telegram request failed")


def parse_time(value):
    if not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(value)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None


def process_status(status, count, state, dry_run=False, now=None, notifier=send_alert):
    now = now or dt.datetime.now(dt.timezone.utc)
    available = status == "AVAILABLE"
    current = "AVAILABLE" if available else "UNAVAILABLE"
    was_available = state["last_status"] == "AVAILABLE"
    last_alert = parse_time(state["last_alert_ts"])
    cooldown_over = last_alert is None or now - last_alert >= dt.timedelta(hours=6)
    should_alert = available and (not was_available or cooldown_over)
    state["last_status"] = current
    state["consecutive_errors"] = 0
    state["stopped_reason"] = None
    if should_alert:
        message = f"[silent-oracle-1][a1-capacity] A1 capacity AVAILABLE (available_count={count})."
        if dry_run:
            log("info", "Dry run would send capacity alert", status=current, available_count=count)
        else:
            notifier(message)
            state["last_alert_ts"] = now.isoformat(timespec="seconds")
            log("info", "Capacity alert sent", status=current, available_count=count)
    else:
        log("info", "Capacity status checked", status=current, available_count=count)
    return state


def error_status(error):
    return getattr(error, "status", getattr(error, "code", None))


class RetryExhausted(Exception):
    pass


def call_with_backoff(operation, state, sleep):
    for attempt in range(3):
        try:
            return operation()
        except Exception as error:
            code = error_status(error)
            if code not in (429,) and not (isinstance(code, int) and 500 <= code <= 599):
                raise
            state["consecutive_errors"] += 1
            if attempt == 2:
                log("warn", "Capacity API retry limit reached", http_status=code,
                    consecutive_errors=state["consecutive_errors"])
                raise RetryExhausted from error
            delay = 2 ** attempt
            log("warn", "Capacity API temporarily unavailable; retrying",
                http_status=code, retry_in_seconds=delay)
            sleep(delay)


def stop_once(reason, state, notifier, dry_run):
    if state["stopped_reason"] != reason:
        message = f"[silent-oracle-1][a1-capacity] Monitoring stopped: {reason}."
        if not dry_run:
            try:
                notifier(message)
                state["last_alert_ts"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            except Exception:
                log("error", "Stop alert failed", reason=reason)
        state["stopped_reason"] = reason
    log("error", "Monitoring stopped", reason=reason)


def run(args, api_factory=OciApi, notifier=send_alert, sleep=time.sleep):
    state_path = pathlib.Path(os.environ.get("A1_STATE_FILE", DEFAULT_STATE))
    state = read_state(state_path)
    if args.dry_run:
        status = args.dry_run_status
        state = process_status(status, None, state, dry_run=True)
        write_state(state_path, state)
        return 0
    try:
        config = settings()
        api = api_factory(config)
        if call_with_backoff(lambda: api.existing_a1(config), state, sleep):
            stop_once("existing_a1_instance", state, notifier, False)
            write_state(state_path, state)
            return 0
        status, count = call_with_backoff(lambda: api.capacity(config), state, sleep)
        state = process_status(status, count, state, notifier=notifier)
        write_state(state_path, state)
        return 0
    except RetryExhausted:
        write_state(state_path, state)
        return 1
    except Exception as error:
        code = error_status(error)
        if code in (401, 403):
            state["consecutive_errors"] += 1
            stop_once(f"authorization_{code}", state, notifier, False)
            write_state(state_path, state)
            return 1
        state["consecutive_errors"] += 1
        write_state(state_path, state)
        log("error", "Capacity check failed", error_type=type(error).__name__,
            consecutive_errors=state["consecutive_errors"])
        return 1


def rotate_stdout_log():
    """cron redirects stdout to ~/a1-capacity.log; keep the shared 1 MB x 3 / 14-day cap."""
    log_path = os.environ.get("A1_CAPACITY_LOG") or str(pathlib.Path.home() / "a1-capacity.log")
    silent_log.rotate_if_needed(log_path)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check OCI A1 capacity and alert on availability.")
    parser.add_argument("--dry-run", action="store_true", help="Skip OCI and Telegram network calls.")
    parser.add_argument("--dry-run-status", choices=("AVAILABLE", "UNAVAILABLE"), default="UNAVAILABLE")
    rotate_stdout_log()
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())