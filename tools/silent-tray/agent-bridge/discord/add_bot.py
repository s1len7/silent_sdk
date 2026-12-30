# 디스코드 봇 프로필 등록과 이름 변경, 초대 링크 생성을 한다.
# 토큰은 환경변수 DISCORD_BOT_TOKEN_TMP 로만 받고 출력하지 않는다.
import argparse
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

BASE = pathlib.Path(__file__).resolve().parent
PERMISSIONS = 274878008320

# 공통 로그 라이브러리(tools/silent-tray/agent-bridge/silent_log.py)를 같은 도구 안에서 불러온다
sys.path.insert(0, str(BASE.parent))
import silent_log  # noqa: E402

silent_log.configure(module="discord", file="")


def invite_url(application_id: str) -> str:
    return (
        "https://discord.com/oauth2/authorize"
        f"?client_id={application_id}&scope=bot&permissions={PERMISSIONS}"
    )


def add_profile(name: str, application_id: str) -> None:
    for filename in ("config.json", "config.example.json"):
        path = BASE / filename
        if not path.exists():
            continue
        raw = path.read_bytes()
        has_bom = raw.startswith(b"\xef\xbb\xbf")
        newline = "\r\n" if b"\r\n" in raw else "\n"
        config = json.loads(raw.decode("utf-8-sig"))
        profiles = config.setdefault("profiles", {})
        profile = profiles.setdefault(name, {})
        profile.update(
            {
                "token_env": f"DISCORD_{name.upper()}_TOKEN",
                "default_model": name,
                "application_id": application_id,
            }
        )
        profiles[name] = profile
        text = json.dumps(config, ensure_ascii=False, indent=2) + newline
        if newline == "\r\n":
            text = text.replace("\n", "\r\n")
        path.write_bytes((b"\xef\xbb\xbf" if has_bom else b"") + text.encode("utf-8"))
        silent_log.log("info", f"profile added: {filename}")


def rename_bot(name: str, token: str) -> None:
    data = json.dumps({"username": f"silent-{name}"}).encode()
    request = urllib.request.Request(
        "https://discord.com/api/v10/users/@me",
        data=data,
        method="PATCH",
        headers={
            "Authorization": "Bot " + token,
            "Content-Type": "application/json",
            "User-Agent": "silent-sdk-setup",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            me = json.load(response)
        silent_log.log("info", f"renamed: {me['username']}")
    except urllib.error.HTTPError as exc:
        silent_log.log("error", f"rename failed: {exc.code} {exc.read().decode()[:200]}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("application_id")
    args = parser.parse_args()
    add_profile(args.name, args.application_id)
    token = os.environ.get("DISCORD_BOT_TOKEN_TMP", "")
    if token:
        rename_bot(args.name, token)
    print("invite: " + invite_url(args.application_id))


if __name__ == "__main__":
    main()
