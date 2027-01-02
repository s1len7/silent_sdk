#!/usr/bin/env python3
# 허용 목록 프로젝트의 이미지를 받아 보고, 바뀐 프로젝트만 DSM API로 다시 만드는 자동 업데이트
# DSM 작업 스케줄러가 매일 05:10에 root로 실행함 (WUD 05:00 검사 뒤)
#   python3 auto-update.py            평소 실행
#   python3 auto-update.py --dry-run  받아서 변경 여부만 보고, 다시 만들지 않음
#   python3 auto-update.py --simulate 변경이 있다고 가정하고 빌드·롤백 경로를 시험함 (헬스체크 일부러 실패)
import fcntl
import json
import os
import subprocess
import sys
import time
import urllib.request

import silent_log

DOCKER = "/usr/local/bin/docker"
SYNOWEBAPI = "/usr/syno/bin/synowebapi"
BASE = "/volume1/docker/auto-update"
STATE_FILE = os.path.join(BASE, "state.json")
LOG_DIR = os.path.join(BASE, "logs")
WUD_ENV = "/volume1/docker/wud/.env"
HEALTH_TIMEOUT = 300  # 프로젝트당 헬스체크 최대 5분

# 자동 업데이트 허용 목록: 프로젝트 이름 -> 헬스체크 주소와 Host 헤더
PROJECTS = {
    "homepage": {
        "health_url": "http://127.0.0.1:33003/",
        "health_host": "silent-nas.local:33003",
    },
}


silent_log.configure(module="auto-update", console=False)


def log(level, msg, **fields):
    line = silent_log.format_line(level, msg, fields)
    print(line, flush=True)
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(os.path.join(LOG_DIR, time.strftime("%Y-%m-%d") + ".log"), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass  # 로그 파일 실패가 업데이트를 죽이지 않는다.


def run(args, timeout=600):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


def docker(*args, timeout=600):
    return run([DOCKER] + list(args), timeout=timeout)


def ntfy(title, body):
    # ntfy 주소와 토큰은 WUD 프로젝트 .env에서 읽음 (비밀값을 복사해 두지 않음)
    env = {}
    try:
        for line in open(WUD_ENV):
            if "=" in line:
                k, v = line.strip().split("=", 1)
                env[k] = v
        # WUD 주소의 silent-nas.local은 NAS 호스트에서 안 풀리므로 127.0.0.1로 바꿈
        import urllib.parse
        parts = urllib.parse.urlsplit(env["WUD_NTFY_URL"])
        url = urllib.parse.urlunsplit(
            (parts.scheme, "127.0.0.1:%s" % parts.port, "", "", ""))
        req = urllib.request.Request(
            url + "/nas-updates",
            data=body.encode(),
            headers={"Title": title,
                     "Authorization": "Bearer " + env["WUD_NTFY_TOKEN"]},
        )
        urllib.request.urlopen(req, timeout=15)
    except Exception as e:
        log("warn", "ntfy_failed", error=repr(e))


def syno(method, **params):
    # root 작업에서도, 수동 실행(silent 계정, synowebapi만 무비밀번호 sudo)에서도 되게 sudo 경유
    args = ["sudo", "-n", SYNOWEBAPI, "--exec", "api=SYNO.Docker.Project",
            "method=" + method, "version=1"]
    args += ["%s=%s" % (k, json.dumps(v)) for k, v in params.items()]
    out = run(args).stdout
    start = out.rfind("\n{")
    start = start + 1 if start >= 0 else out.find("{")
    return json.loads(out[start:]) if start >= 0 else {}


def project_id(name):
    for pid, project in syno("list").get("data", {}).items():
        if project["name"] == name:
            return pid
    return None


def build(name):
    pid = project_id(name)
    if not pid:
        log("error", "project_not_found", project=name)
        return False
    result = syno("build_stream", id=pid)
    for _ in range(2):
        if result.get("success"):
            break
        # 컨테이너를 다시 만든 빌드는 프로필 생성 때문에 1202로 끝날 수 있음, 기다렸다 재시도
        log("warn", "build_retry", project=name, error=result.get("error"))
        time.sleep(20)
        result = syno("build_stream", id=pid)
    return bool(result.get("success"))


def containers(name):
    out = docker("ps", "-a", "--filter",
                 "label=com.docker.compose.project=" + name,
                 "--format", "{{.Names}}").stdout
    result = []
    for cname in out.split():
        # 태그가 새 이미지로 옮겨 가면 ps의 Image가 ID로 바뀌므로 Config.Image(원래 참조)를 씀
        ref = docker("inspect", "--format", "{{.Config.Image}}", cname).stdout.strip()
        image_id = docker("inspect", "--format", "{{.Image}}", cname).stdout.strip()
        result.append({"name": cname, "ref": ref, "image_id": image_id})
    return result


def healthy(name, cfg, force_fail=False):
    deadline = time.time() + HEALTH_TIMEOUT
    while time.time() < deadline:
        ok = True
        for c in containers(name):
            state = docker("inspect", "--format",
                           "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}",
                           c["name"]).stdout.strip()
            status, _, health = state.partition("|")
            if status != "running" or health in ("unhealthy", "starting"):
                ok = False
        if ok and cfg.get("health_url"):
            try:
                req = urllib.request.Request(cfg["health_url"],
                                             headers={"Host": cfg["health_host"]})
                code = urllib.request.urlopen(req, timeout=10).status
                ok = code < 400
            except Exception as exc:
                log("warn", "health_check_failed", url=cfg["health_url"], error=repr(exc))
                ok = False
        if ok and not force_fail:
            return True
        if force_fail:
            return False
        time.sleep(10)
    return False


def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        log("warn", "state_load_failed", path=STATE_FILE, error=repr(exc))
        return {}


def save_state(state):
    os.makedirs(BASE, exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)


def prune_old(state):
    # 지난 실행에서 성공한 업데이트의 옛 이미지를 지움
    for image_id in state.pop("old_images", []):
        r = docker("rmi", image_id)
        log("info", "prune_old_image", id=image_id[:19], ok=r.returncode == 0)


def update_project(name, cfg, dry_run, simulate, state):
    changed = []
    for c in containers(name):
        if simulate:
            changed.append(c)
            continue
        r = docker("pull", c["ref"], timeout=900)
        if r.returncode != 0:
            log("warn", "pull_retry", project=name, container=c["name"], error=repr((r.stderr or r.stdout)[-200:]))
            time.sleep(30)
            r = docker("pull", c["ref"], timeout=900)
        if r.returncode != 0:
            log("error", "pull_failed", project=name, container=c["name"], error=repr((r.stderr or r.stdout)[-200:]))
            ntfy("NAS auto update failed", "%s: pull failed for %s" % (name, c["ref"]))
            return
        new_id = docker("image", "inspect", "--format", "{{.Id}}", c["ref"]).stdout.strip()
        if new_id != c["image_id"]:
            c["new_id"] = new_id
            changed.append(c)
            log("info", "image_changed", project=name, container=c["name"], old=c["image_id"][:19], new=new_id[:19])
    if not changed:
        log("info", "no_update", project=name)
        return
    if dry_run:
        log("info", "dry_run_would_build", project=name, containers=",".join(c["name"] for c in changed))
        return

    tag = " [test]" if simulate else ""
    # 빌드가 1202로 끝나도 컨테이너가 새 이미지로 떠 있으면 성공으로 봄
    build(name)
    on_new = all(
        docker("inspect", "--format", "{{.Image}}", c["name"]).stdout.strip()
        == c.get("new_id", c["image_id"]) for c in changed)
    if on_new and healthy(name, cfg, force_fail=simulate):
        state["old_images"] = [c["image_id"] for c in changed]
        log("info", "updated", project=name, containers=",".join(c["name"] for c in changed))
        ntfy("NAS auto update done" + tag,
             "%s updated: %s" % (name, ", ".join(c["name"] for c in changed)))
        return

    # 실패하면 옛 이미지로 태그를 되돌려 다시 빌드
    log("error", "update_failed_rolling_back", project=name)
    for c in changed:
        docker("tag", c["image_id"], c["ref"])
    rolled = build(name) and healthy(name, cfg)
    log("info", "rollback_done", project=name, ok=rolled)
    ntfy("NAS auto update failed" + tag,
         "%s update failed, rollback %s" % (name, "ok" if rolled else "FAILED"))


def main():
    dry_run = "--dry-run" in sys.argv
    simulate = "--simulate" in sys.argv
    os.makedirs(BASE, exist_ok=True)
    lock = open(os.path.join(BASE, "lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("warn", "already_running")
        return
    state = load_state()
    if not dry_run and not simulate:
        prune_old(state)
    for name, cfg in PROJECTS.items():
        update_project(name, cfg, dry_run, simulate, state)
    save_state(state)
    # 30일 지난 로그 정리
    cutoff = time.time() - 30 * 86400
    for f in os.listdir(LOG_DIR) if os.path.isdir(LOG_DIR) else []:
        path = os.path.join(LOG_DIR, f)
        if os.path.getmtime(path) < cutoff:
            os.remove(path)


if __name__ == "__main__":
    main()
