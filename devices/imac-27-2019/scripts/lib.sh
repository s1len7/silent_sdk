#!/usr/bin/env bash
# imac-27-2019 모듈 공통 함수 (macOS 기본 bash 3.2에서도 동작하게 작성)
# silent-log 공통 로그(log_console). 못 찾으면 기존 echo와 같은 출력으로 폴백해 셋업이 멈추지 않음
if ! declare -F log_console >/dev/null 2>&1; then
    _silent_log_src="${BASH_SOURCE[0]:-}"
    if [[ -n "$_silent_log_src" && -f "$(dirname "$_silent_log_src")/../../../tools/silent-log/silent-log.sh" ]]; then
        # shellcheck disable=SC1091
        source "$(dirname "$_silent_log_src")/../../../tools/silent-log/silent-log.sh" 2>/dev/null || true
    fi
    if ! declare -F log_console >/dev/null 2>&1; then
        log_console() { printf '%s\n' "${2:-}"; }
    fi
    unset _silent_log_src
fi

SKIP_EXIT=3

# 이미 설정돼 있음을 알리고 종료 코드 3(SKIP)으로 끝냄
skip_done() {
    log_console 'lib' "$1, skipped"
    exit "$SKIP_EXIT"
}

# 사용자 범위 Node.js 위치와 명령 링크 위치 (~/.local/bin은 Claude Code 네이티브 설치와 같은 폴더)
LOCAL_BIN="$HOME/.local/bin"
NODE_DIR="$HOME/.local/node"

# 사용자 Node.js의 npm으로 패키지를 전역 설치하고, 명령을 ~/.local/bin에 링크
# 사용법: npm_global_install <패키지> <명령>
npm_global_install() {
    local package="$1" command_name="$2"
    if [[ ! -x "$NODE_DIR/bin/npm" ]]; then
        log_console 'lib' "Node.js not found in $NODE_DIR. Run scripts/setup_nodejs.sh first" >&2
        return 1
    fi
    # npm이 실행하는 설치 스크립트도 이 Node.js를 쓰게 함
    PATH="$NODE_DIR/bin:$PATH" "$NODE_DIR/bin/npm" install -g --prefix "$NODE_DIR" \
        --allow-scripts="${package%@*}" "$package" --loglevel error
    if [[ ! -x "$NODE_DIR/bin/$command_name" ]]; then
        log_console 'lib' "$command_name not found after install: $NODE_DIR/bin/$command_name" >&2
        return 1
    fi
    mkdir -p "$LOCAL_BIN"
    ln -sf "$NODE_DIR/bin/$command_name" "$LOCAL_BIN/$command_name"
    log_console 'lib' "Installed $package: $LOCAL_BIN/$command_name -> $NODE_DIR/bin/$command_name"
}

# 텔레메트리 끄기 공통 함수: 각 모듈이 공식 opt-out(설정 파일 값, 셸 환경 변수)을
# 기본 off로 맞추고, 다시 실행하면 지워졌거나 다시 켜진 설정을 복구함.
# 바꾼 게 있으면 *_changed 전역 변수가 1이 되어 SKIP 판정에 쓸 수 있음

# JSON 설정 파일에 값을 깊게 병합함 (다른 키는 그대로 둠, 파일이 없으면 만듦).
# 잘못된 JSON은 덮어쓰지 않고 실패함. 사용법: json_set_values <파일> '<JSON 객체>'
json_config_changed=0
json_set_values() {
    local file="$1" values="$2" current='{}' merged tmp_file
    json_config_changed=0
    if ! command -v jq >/dev/null 2>&1; then
        log_console 'lib' "jq not found. macOS 15 or later includes /usr/bin/jq" >&2
        return 1
    fi
    if [[ -s "$file" ]]; then
        if ! current="$(jq -e 'if type == "object" then . else error("not an object") end' "$file")"; then
            log_console 'lib' "Invalid JSON in $file, fix or remove it" >&2
            return 1
        fi
    fi
    merged="$(jq --argjson values "$values" '. * $values' <<<"$current")"
    if [[ -s "$file" && "$(jq -S . <<<"$current")" == "$(jq -S . <<<"$merged")" ]]; then
        return 0
    fi
    mkdir -p "$(dirname "$file")"
    tmp_file="$(mktemp "$(dirname "$file")/.json-set.XXXXXX")"
    jq . <<<"$merged" > "$tmp_file"
    mv "$tmp_file" "$file"
    json_config_changed=1
    log_console 'lib' "Telemetry off: $values in $file"
}

# TOML 파일의 한 섹션 값만 바꿈 (나머지 내용은 그대로 둠).
# 사용법: toml_set_value <파일> <섹션> <키> <값>
toml_config_changed=0
toml_set_value() {
    local file="$1" section="$2" key="$3" value="$4" tmp_file
    toml_config_changed=0
    mkdir -p "$(dirname "$file")"
    [[ -f "$file" ]] || : > "$file"
    tmp_file="$(mktemp "$(dirname "$file")/.toml-set.XXXXXX")"
    awk -v section="$section" -v key="$key" -v value="$value" '
        BEGIN { in_section = 0; seen_section = 0; done = 0 }
        /^\[.*\][[:space:]]*$/ {
            if (in_section && !done) { print key " = " value; done = 1 }
            header = $0
            gsub(/[[:space:]]/, "", header)
            in_section = (header == "[" section "]")
            if (in_section) seen_section = 1
            print
            next
        }
        in_section && $0 ~ "^[[:space:]]*" key "[[:space:]]*=" {
            if (!done) { print key " = " value; done = 1 }
            next
        }
        { print }
        END {
            if (!done) {
                if (!seen_section) { print ""; print "[" section "]" }
                print key " = " value
            }
        }' "$file" > "$tmp_file"
    if cmp -s "$file" "$tmp_file"; then
        rm -f "$tmp_file"
        return 0
    fi
    mv "$tmp_file" "$file"
    toml_config_changed=1
    log_console 'lib' "Telemetry off: [$section] $key = $value in $file"
}

# ~/.zshrc에 export 줄을 맞춤 (같은 이름의 옛 줄은 지움, 새 터미널부터 적용).
# 사용법: set_shell_env <이름> <값>
shell_env_changed=0
set_shell_env() {
    local name="$1" value="$2" profile="$HOME/.zshrc" line="export $1=$2" tmp_file
    shell_env_changed=0
    if [[ -f "$profile" ]] && grep -qxF "$line" "$profile"; then
        return 0
    fi
    if [[ -f "$profile" ]] && grep -q "^export $name=" "$profile"; then
        tmp_file="$(mktemp "$HOME/.zshrc.XXXXXX")"
        grep -v "^export $name=" "$profile" > "$tmp_file" || true
        cat "$tmp_file" > "$profile"
        rm -f "$tmp_file"
    fi
    if [[ -s "$profile" && -n "$(tail -c 1 "$profile")" ]]; then
        printf '\n' >> "$profile"
    fi
    printf '%s\n' "$line" >> "$profile"
    shell_env_changed=1
    log_console 'lib' "Telemetry off: export $name=$value in $profile (applies to new terminals)"
}

# 에이전트 감지: 설정 폴더가 아니라 실행 파일 존재로 설치 여부를 판단함.
# 설정 폴더는 설치 전에 만들어지기도, 첫 실행 뒤에 생기기도 해서 양쪽 다 틀릴 수 있음.
# PATH에 없어도 알려진 설치 위치(~/.local/bin, ~/.local/node/bin)를 확인함.
# 애드온 대상 정본 표는 devices/imac-27-2019/AGENTS.md에 있음.
agent_exe_path() {
    local name="$1" found
    found="$(command -v "$name" 2>/dev/null || true)"
    if [[ -n "$found" ]]; then
        printf '%s\n' "$found"
        return 0
    fi
    if [[ -x "$LOCAL_BIN/$name" ]]; then
        printf '%s\n' "$LOCAL_BIN/$name"
        return 0
    fi
    if [[ "$name" == "cursor" && -x "/Applications/Cursor.app/Contents/MacOS/Cursor" ]]; then
        printf '%s\n' "/Applications/Cursor.app/Contents/MacOS/Cursor"
        return 0
    fi
    if [[ -x "$NODE_DIR/bin/$name" ]]; then
        printf '%s\n' "$NODE_DIR/bin/$name"
        return 0
    fi
    return 1
}

agent_config_home() {
    case "$1" in
        claude)   printf '%s\n' "$HOME/.claude" ;;
        opencode) printf '%s\n' "$HOME/.config/opencode" ;;
        kilo)     printf '%s\n' "$HOME/.config/kilo" ;;
        codex)    printf '%s\n' "$HOME/.codex" ;;
        gemini)   printf '%s\n' "$HOME/.gemini" ;;
        cline)    printf '%s\n' "$HOME/.cline" ;;
        agy)      printf '%s\n' "$HOME/.gemini/antigravity-cli" ;;
        cursor)   printf '%s\n' "$HOME/.cursor" ;;
        copilot)  printf '%s\n' "$HOME/.copilot" ;;
        *)        printf '\n' ;;
    esac
}

# 설정 폴더는 있는데 실행 파일이 없으면 등록이 빠진 것이므로 경고로 남김.
# 사용법: warn_agent_skipped "<표시 이름>" <명령 이름>
warn_agent_skipped() {
    local label="$1" name="$2" home_dir
    home_dir="$(agent_config_home "$name")"
    if [[ -n "$home_dir" && -d "$home_dir" ]]; then
        log_console 'lib' "Warning: $label config exists ($home_dir) but the $name command was not found, registration skipped" >&2
    else
        log_console 'lib' "$label is not installed, registration skipped"
    fi
}
