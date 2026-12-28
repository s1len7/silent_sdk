---
name: config-hygiene
description: "새 도구나 스크립트에 JSON/YAML/TOML/ENV 등 설정 파일·런타임 상태 파일을 만들 때 사용한다. *.example.* 템플릿에 실제 값 대신 placeholder만 넣고, 같은 커밋에서 실제 설정·상태 파일을 .gitignore에 등록하며 검증한다."
metadata:
  author: silent
  origin: custom
---

# 설정·상태 파일 위생 (`config-hygiene`)

새 도구나 스크립트에 설정 파일(`config.json`, `settings.json`, `.env` 등) 또는 런타임 상태 파일(`state.json`, `*.log` 등)을 추가할 때, **생성 시점에 반드시 `.gitignore`와 placeholder 분리를 한 번에 끝낸다.**

## 언제 쓰는가

- `tools/*`, `devices/*` 등에 `config.example.json` / `config.json` / `state.json`을 새로 만들 때
- 기존 도구가 실제 URL·도메인·이메일·로컬 경로·숫자 ID(Discord/Slack 등)·토큰을 설정 파일로 분리할 때

## 필수 절차 (생성 시점 동일 커밋)

1. **템플릿과 런타임 파일 분리 (`coding-and-logging.md` §7)**
   - **저장소 내부 전용**: 모든 `tools/` 설정·상태·런타임 파일은 `~/silent_sdk` 바깥(`%LOCALAPPDATA%`, `~/.config` 등)에 만들지 않는다.
   - Git 추적 파일: `tools/<도구명>/config.example.json` (또는 `*.example.*`)
   - Git 제외 파일: `tools/<도구명>/config.json`, `state.json`, `*.log`, `*.bak*`, 토큰 파일
2. **예시 파일은 placeholder만 사용**
   - 도메인·URL: `https://example.com/health`, `example.com`
   - 사용자·채널 ID: `<discord-channel-id>`, `<discord-user-id>`
   - 호스트·경로: `<host-label>`, `~/...`, `%USERPROFILE%`
   - **금지**: 실제 도메인(`synology.me`, `workers.dev` 등), 실제 이메일·계정명, `C:\Users\<실제계정>`, 17~20자리 Discord snowflake ID, 토큰·비밀번호
3. **같은 커밋에서 `.gitignore` 등록**
   - 루트 `.gitignore`(또는 해당 폴더 `.gitignore`)에 실제 런타임 파일 경로를 바로 추가한다.
   - 예:
     ```gitignore
     # <도구명> runtime files (real URLs/IDs and local state)
     tools/<도구명>/config.json
     tools/<도구명>/state.json
     ```
4. **README에 채우는 순서 1줄 포함**
   - `cp config.example.json config.json` 후 실제 값을 채우고, 비밀값은 환경변수·Vaultwarden으로 주입한다고 안내한다.
5. **커밋 전 기계적 검증 (필수)**
   ```sh
   git check-ignore -v tools/<도구명>/config.json tools/<도구명>/state.json
   sh .githooks/check-example-secrets.sh tools/<도구명>/config.example.json
   ```
   - `git check-ignore`가 매칭 줄을 출력해야 통과다.
   - `check-example-secrets.sh`가 `exit 0`이어야 통과다.

## 금지

- *"일단 올리고 나중에 `.gitignore` 추가"* 금지 — 생성 커밋과 `.gitignore` 커밋을 쪼개지 않는다.
- 실제 설정값을 예시 파일에 적어 두고 *"커밋 전 지우세요"* 주석으로 대신하는 것 금지.
