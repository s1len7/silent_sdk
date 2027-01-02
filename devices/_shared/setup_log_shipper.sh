#!/usr/bin/env bash
# 실패한 셋업 로그를 설정된 수신 전용 HTTPS 엔드포인트로 보냄 (opt-in)
# 설계: docs/architecture/setup-log-reporting.md
# - 전송은 opt-in이다. SILENT_INBOX_URL, SILENT_INBOX_TOKEN,
#   SILENT_SDK_LOG_PUBKEY_FILE(공개키 PEM 경로)을 환경변수 또는 상위 폴더 .env로
#   모두 지정한 경우에만 동작한다. 기본값은 비어 있고, 설정이 없으면 조용히
#   건너뛰어 로컬 로그만 남긴다.
# - 묶음: setup.log + *-install.log(비밀값 가림) + meta.json을 zip으로 압축,
#   AES-256-CBC 암호화, 키는 설정한 공개키(RSA OAEP-SHA256)로 감쌈
# - 형식 silent-log-v3: 머리글, 감싼 키, IV, 암호문, HMAC-SHA256 태그
#   (MAC 키 SHA256(aesKey || 'silent-sdk-log-mac-v3'), 태그는 머리글+IV+암호문)
# - 암호화한 묶음은 대기열에 먼저 저장하고, 접수 응답의 해시가
#   일치할 때만 지움. 즉시 3회 재시도, 다음 셋업 실행 때 다시 보냄
# - 보조 채널 sendm8은 SILENT_LOG_SENDM8_FORM을 명시한 경우에만 사용(기본 비활성)
# - 사용법: setup_log_shipper.sh --retry-only
#           setup_log_shipper.sh --log-dir <폴더> --device <장비> --failed <쉼표 목록>
#           setup_log_shipper.sh --is-configured  (설정됨이면 exit 0, 아니면 exit 1)
set -uo pipefail

log_url="${SILENT_INBOX_URL:-}"
log_token="${SILENT_INBOX_TOKEN:-}"
log_pubkey_file="${SILENT_SDK_LOG_PUBKEY_FILE:-}"
sendm8_form="${SILENT_LOG_SENDM8_FORM:-}"

read_env_value() {
    sed -n "s/^[[:space:]]*${2}[[:space:]]*=[[:space:]]*//p" "$1" | head -1 | tr -d '\r' |
        sed -e 's/[[:space:]]*$//' -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'$/\1/"
}

# Receive endpoint, write-only token, encryption public key and the optional
# sendm8 form id come from env or the nearest .env; nothing is built in.
if [[ -z "$log_url" || -z "$log_token" || -z "$log_pubkey_file" || -z "$sendm8_form" ]]; then
    _dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    while [[ "$_dir" != "/" ]]; do
        _env="$_dir/.env"
        if [[ -f "$_env" ]]; then
            [[ -n "$log_url" ]] || log_url="$(read_env_value "$_env" SILENT_INBOX_URL)"
            [[ -n "$log_token" ]] || log_token="$(read_env_value "$_env" SILENT_INBOX_TOKEN)"
            if [[ -z "$log_pubkey_file" ]]; then
                log_pubkey_file="$(read_env_value "$_env" SILENT_SDK_LOG_PUBKEY_FILE)"
                if [[ -n "$log_pubkey_file" && "$log_pubkey_file" != /* ]]; then
                    log_pubkey_file="$_dir/$log_pubkey_file"
                fi
            fi
            [[ -n "$sendm8_form" ]] || sendm8_form="$(read_env_value "$_env" SILENT_LOG_SENDM8_FORM)"
            if [[ -n "$log_url" && -n "$log_token" && -n "$log_pubkey_file" ]]; then break; fi
        fi
        _dir="$(dirname "$_dir")"
    done
fi
queue_dir="${SILENT_SDK_LOG_QUEUE:-${XDG_DATA_HOME:-$HOME/.local/share}/silent-sdk/log-queue}"

shipping_configured() {
    [[ -n "$log_url" && -n "$log_token" && -n "$log_pubkey_file" && -f "$log_pubkey_file" ]]
}


hex_to_bin() {
    local hex="$1" i
    for ((i = 0; i < ${#hex}; i += 2)); do
        # shellcheck disable=SC2059
        printf "\\$(printf '%03o' "0x${hex:i:2}")"
    done
}

json_escape() {
    printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'
}

receipt_code() {
    local chars='ABCDEFGHJKLMNPQRSTUVWXYZ23456789' out='' i n
    for i in $(seq 1 8); do
        n=$(od -An -N1 -tu1 /dev/urandom | tr -d ' ')
        out="$out${chars:$((n % ${#chars})):1}"
    done
    printf '%s' "$out"
}

sha256_hex() {
    if command -v sha256sum >/dev/null; then sha256sum "$1" | cut -d' ' -f1
    else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

local_ip() {
    local ip=''
    if command -v ip >/dev/null; then
        ip=$(ip route get 1.1.1.1 2>/dev/null | sed -n 's/.*src \([0-9.]*\).*/\1/p' | head -1)
    fi
    if [[ -z "$ip" ]] && command -v ipconfig >/dev/null; then
        ip=$(ipconfig getifaddr en0 2>/dev/null || true)
    fi
    if [[ -z "$ip" ]]; then
        ip=$(hostname -I 2>/dev/null | awk '{print $1}')
    fi
    printf '%s' "$ip"
}

redact() {
    # sed의 I 플래그는 macOS 11 미만에서 안 되므로 대소문자를 문자 클래스로 씀
    sed -E \
        -e 's/(([Tt][Oo][Kk][Ee][Nn]|[Pp][Aa][Ss][Ss][Ww][Oo][Rr][Dd]|[Pp][Aa][Ss][Ss][Ww][Dd]|[Ss][Ee][Cc][Rr][Ee][Tt]|[Aa][Pp][Ii][_-]?[Kk][Ee][Yy]|[Aa][Uu][Tt][Hh][Oo][Rr][Ii][Zz][Aa][Tt][Ii][Oo][Nn])[[:space:]]*[:=][[:space:]]*)[^[:space:]]+/\1<redacted>/g' \
        -e 's/([Bb][Ee][Aa][Rr][Ee][Rr][[:space:]]+)[^[:space:]]+/\1<redacted>/g' \
        -e 's/(ghp_|github_pat_|gho_|sk-|AKIA)[A-Za-z0-9_-]{8,}/<redacted>/g' \
        "$1"
}

# OAEP-SHA256을 지원하는 openssl 찾기. 맥 기본 LibreSSL은 rsa_oaep_md 옵션이 없어
# Homebrew OpenSSL을 먼저 찾고, 실제로 감싸 보아 성공하는 것만 씀
find_openssl() {
    local pub="$1" key="$2" cand
    for cand in "${SILENT_SDK_OPENSSL:-}" \
        /opt/homebrew/opt/openssl@3/bin/openssl \
        /usr/local/opt/openssl@3/bin/openssl \
        /opt/homebrew/bin/openssl /usr/local/bin/openssl openssl; do
        [[ -n "$cand" ]] || continue
        command -v "$cand" >/dev/null 2>&1 || continue
        if "$cand" pkeyutl -encrypt -pubin -inkey "$pub" \
            -pkeyopt rsa_padding_mode:oaep -pkeyopt rsa_oaep_md:sha256 \
            -pkeyopt rsa_mgf1_md:sha256 -in "$key" >/dev/null 2>&1; then
            printf '%s' "$cand"; return 0
        fi
    done
    return 1
}

# python3 스텁(맥 명령행 도구 미설치)은 command -v만으로 못 거르므로 실행해 봄
bundle_zip() {
    local stage="$1" zip="$2"
    rm -f "$zip"
    if command -v python3 >/dev/null && python3 -c 'import zipfile' >/dev/null 2>&1; then
        python3 - "$stage" "$zip" <<'PYEOF'
import os, sys, zipfile
stage, out = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
    for name in sorted(os.listdir(stage)):
        if name != 'bundle.zip':
            z.write(os.path.join(stage, name), name)
PYEOF
        [[ -s "$zip" ]] && return 0
        rm -f "$zip"
    fi
    if command -v zip >/dev/null; then
        (cd "$stage" && zip -q bundle.zip ./*) && [[ -s "$zip" ]]
        return $?
    fi
    return 1
}

make_bundle() {
    local log_dir="$1" device="$2" failed="$3"
    local code stage zip aes_key iv wrapped cipher mac_key mac payload
    code=$(receipt_code)
    stage=$(mktemp -d)
    local files=() f
    [[ -f "$log_dir/setup.log" ]] && files+=("$log_dir/setup.log")
    for f in "$log_dir"/*-install.log; do [[ -f "$f" ]] && files+=("$f"); done
    local names=''
    for f in "${files[@]:-}"; do
        [[ -n "$f" ]] || continue
        redact "$f" > "$stage/$(basename "$f")"
        names="$names\"$(basename "$f")\","
    done
    local host user ip created failed_json=''
    host=$(hostname); user="${SUDO_USER:-${USER:-$(id -un)}}"; ip=$(local_ip)
    created=$(date +%Y-%m-%dT%H:%M:%S%z)
    created="${created:0:22}:${created:22:2}"
    local IFS=','
    for f in $failed; do [[ -n "$f" ]] && failed_json="$failed_json\"$(json_escape "$f")\","; done
    unset IFS
    cat > "$stage/meta.json" <<EOF
{"device":"$(json_escape "$device")","host":"$(json_escape "$host")","user":"$(json_escape "$user")","local_ip":"$ip","receipt":"$code","failed_steps":[${failed_json%,}],"created":"$created","files":[${names%,}]}
EOF
    zip="$stage/bundle.zip"
    if ! bundle_zip "$stage" "$zip"; then
        echo "Setup log send skipped: no usable zip or python3 to bundle logs. Original log kept in $log_dir" >&2
        rm -rf "$stage"; return 1
    fi
    # 본문이 base64라 5MB 서버 상한보다 충분히 작게 유지
    if [[ $(wc -c < "$zip") -gt 3774873 && -f "$log_dir/setup.log" ]]; then
        rm -f "$stage"/*.log
        tail -c 2097152 "$log_dir/setup.log" > "$stage/tail.log"
        redact "$stage/tail.log" > "$stage/setup.log"; rm -f "$stage/tail.log" "$zip"
        if ! bundle_zip "$stage" "$zip"; then
            echo "Setup log send skipped: no usable zip or python3 to bundle logs. Original log kept in $log_dir" >&2
            rm -rf "$stage"; return 1
        fi
    fi
    local pub="$stage/pub.pem"
    if ! cp "$log_pubkey_file" "$pub" 2>/dev/null; then
        echo "Setup log send skipped: public key file not readable ($log_pubkey_file). Original log kept in $log_dir" >&2
        rm -rf "$stage"; return 1
    fi
    # 빈 묶음을 대기열에 넣지 않도록, 쓸 수 있는 openssl을 먼저 확정함
    aes_key=$(openssl rand -hex 32 2>/dev/null); iv=$(openssl rand -hex 16 2>/dev/null)
    hex_to_bin "$aes_key" > "$stage/key.bin"
    local ssl
    if [[ ${#aes_key} -ne 64 || ${#iv} -ne 32 ]] || ! ssl=$(find_openssl "$pub" "$stage/key.bin"); then
        echo "Setup log send failed: no openssl with RSA OAEP-SHA256 support (macOS LibreSSL cannot). Install OpenSSL 3 (e.g. brew install openssl@3). Original log kept in $log_dir" >&2
        rm -rf "$stage"; return 1
    fi
    cipher=$("$ssl" enc -aes-256-cbc -K "$aes_key" -iv "$iv" -in "$zip" | "$ssl" base64 -A)
    wrapped=$("$ssl" pkeyutl -encrypt -pubin -inkey "$pub" \
        -pkeyopt rsa_padding_mode:oaep -pkeyopt rsa_oaep_md:sha256 \
        -pkeyopt rsa_mgf1_md:sha256 -in "$stage/key.bin" | "$ssl" base64 -A)
    { cat "$stage/key.bin"; printf 'silent-sdk-log-mac-v3'; } > "$stage/macmat.bin"
    mac_key=$("$ssl" dgst -sha256 -r "$stage/macmat.bin" | cut -d' ' -f1)
    { printf 'silent-log-v3'; hex_to_bin "$iv"
      printf '%s' "$cipher" | "$ssl" base64 -d -A; } > "$stage/macdata.bin"
    mac=$("$ssl" dgst -sha256 -mac HMAC -macopt "hexkey:$mac_key" -r "$stage/macdata.bin" | cut -d' ' -f1)
    if [[ -z "$cipher" || -z "$wrapped" || ${#mac} -ne 64 ]]; then
        echo "Setup log send failed: encryption produced empty output. Original log kept in $log_dir" >&2
        rm -rf "$stage"; return 1
    fi
    payload=$(printf 'silent-log-v3\n%s\n%s\n%s\n%s' "$wrapped" \
        "$(hex_to_bin "$iv" | "$ssl" base64 -A)" "$cipher" \
        "$(hex_to_bin "$mac" | "$ssl" base64 -A)")
    mkdir -p "$queue_dir"
    printf '%s' "$payload" > "$queue_dir/$code.enc"
    cat > "$queue_dir/$code.json" <<EOF
{"receipt":"$code","host":"$(json_escape "$host")","user":"$(json_escape "$user")","local_ip":"$ip","device":"$(json_escape "$device")","sha256":"$(sha256_hex "$queue_dir/$code.enc")","created":"$created"}
EOF
    rm -rf "$stage"
    printf '%s' "$code"
}

json_field() {
    sed -n "s/.*\"$2\":\"\([^\"]*\)\".*/\1/p" "$1" | head -1
}

send_one() {
    local info="$1" code sha resp status
    [[ -n "$log_url" ]] || { echo "Setup log: SILENT_INBOX_URL not set; bundle stays queued"; return 1; }
    [[ -n "$log_token" ]] || { echo "Setup log: SILENT_INBOX_TOKEN not set; bundle stays queued"; return 1; }
    code=$(json_field "$info" receipt); sha=$(json_field "$info" sha256)
    [[ -f "$queue_dir/$code.enc" ]] || { rm -f "$info"; return 0; }
    resp=$(mktemp)
    status=$(curl -s -m 30 -o "$resp" -w '%{http_code}' -X POST \
        -H "X-Log-Token: $log_token" \
        -H "X-Log-Sha256: $sha" \
        -H "X-Log-Code: $code" \
        -H "X-Log-Host: $(json_field "$info" host)" \
        -H "X-Log-Device: $(json_field "$info" device)" \
        -H "X-Log-User: $(json_field "$info" user)" \
        -H "X-Log-Local-Ip: $(json_field "$info" local_ip)" \
        --data-binary "@$queue_dir/$code.enc" "$log_url") || status='000'
    local ok=1
    if [[ "$status" == 200 ]] && grep -q "\"sha256\": *\"$sha\"" "$resp" \
        && grep -q "\"receipt\": *\"$code\"" "$resp"; then
        rm -f "$queue_dir/$code.enc" "$info"; ok=0
    fi
    rm -f "$resp"
    return $ok
}

send_via_sendm8() {
    local info="$1" code sha resp status
    [[ -n "$sendm8_form" && "$sendm8_form" != off ]] || return 1
    grep -q '"sendm8_sent"' "$info" && return 1
    code=$(json_field "$info" receipt); sha=$(json_field "$info" sha256)
    [[ -f "$queue_dir/$code.enc" ]] || return 1
    resp=$(mktemp)
    status=$(curl -s -m 60 -o "$resp" -w '%{http_code}' \
        -H 'Accept: application/json' \
        -F "_subject=[silent-sdk log] $code" \
        -F "message=setup log delivery failed; encrypted setup log bundle attached. receipt=$code sha256=$sha" \
        -F "receipt=$code" \
        -F "sha256=$sha" \
        -F "attachment=@$queue_dir/$code.enc;filename=$code.enc;type=application/octet-stream" \
        "https://sendm8.com/f/$sendm8_form") || status='000'
    rm -f "$resp"
    if [[ "$status" == 200 ]]; then
        # 대기열 파일은 지우지 않음: 다음 실행 때 NAS 재전송을 계속함
        sed -i "s/}$/,\"sendm8_sent\":\"$(date +%Y-%m-%dT%H:%M:%S%z)\"}/" "$info"
        echo "Setup log fallback sent via sendm8. Receipt code: $code" >&2
        return 0
    fi
    return 1
}

limit_queue() {
    # 대기열 상한 10건, 보관 7일
    find "$queue_dir" -name '*.json' -mtime +7 -print0 2>/dev/null |
    while IFS= read -r -d '' f; do
        echo "Setup log queue: dropped expired bundle $(basename "$f" .json)"
        rm -f "$f" "$queue_dir/$(basename "$f" .json).enc"
    done
    local count
    count=$(find "$queue_dir" -name '*.json' 2>/dev/null | wc -l)
    while [[ "$count" -gt 10 ]]; do
        local oldest
        oldest=''
        local f
        for f in "$queue_dir"/*.json; do
            [[ -e "$f" ]] || continue
            if [[ -z "$oldest" || "$f" -ot "$oldest" ]]; then oldest="$f"; fi
        done
        [[ -n "$oldest" ]] || break
        echo "Setup log queue: dropped oldest bundle $(basename "$oldest" .json) (cap 10)"
        rm -f "$oldest" "$queue_dir/$(basename "$oldest" .json).enc"
        count=$((count - 1))
    done
}

send_queue() {
    mkdir -p "$queue_dir"
    # 동시 실행 경합 방지: mkdir 잠금
    local lock="$queue_dir/.lock" tries=0
    until mkdir "$lock" 2>/dev/null; do
        tries=$((tries + 1)); [[ $tries -ge 30 ]] && return 0; sleep 1
    done
    trap 'rmdir "$lock" 2>/dev/null' EXIT
    limit_queue
    local attempt info sent=''
    for attempt in 1 2 3; do
        local pending=("$queue_dir"/*.json)
        [[ -e "${pending[0]}" ]] || break
        for info in "${pending[@]}"; do
            if send_one "$info"; then sent="$sent $(basename "$info" .json)"; fi
        done
        pending=("$queue_dir"/*.json)
        [[ -e "${pending[0]}" ]] || break
        [[ $attempt -lt 3 ]] && sleep $((5 * attempt))
    done
    local pending=("$queue_dir"/*.json)
    if [[ -e "${pending[0]}" ]]; then
        for info in "${pending[@]}"; do send_via_sendm8 "$info" || true; done
    fi
    rmdir "$lock" 2>/dev/null; trap - EXIT
    printf '%s' "$sent"
}

main() {
    local log_dir='' device='generic-ubuntu' failed='' retry_only=0
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --retry-only) retry_only=1; shift ;;
            --log-dir) log_dir="$2"; shift 2 ;;
            --device) device="$2"; shift 2 ;;
            --failed) failed="$2"; shift 2 ;;
            *) shift ;;
        esac
    done
    if ! shipping_configured; then
        if [[ $retry_only -eq 0 && -n "$log_dir" ]]; then
            echo "Setup log shipping skipped: not configured (log kept in $log_dir)"
        fi
        return 0
    fi
    if [[ $retry_only -eq 0 && -n "$log_dir" ]]; then
        local code sent
        code=$(make_bundle "$log_dir" "$device" "$failed") || return 0
        if [[ -n "${SILENT_SDK_LOG_NO_SEND:-}" ]]; then
            echo "Setup log queued for retry. Receipt code: $code"; return 0
        fi
        sent=$(send_queue)
        if [[ " $sent " == *" $code "* ]]; then
            echo "Setup log sent for debugging. Receipt code: $code"
        else
            echo "Setup log queued for retry. Receipt code: $code"
        fi
    else
        local sent code
        sent=$(send_queue)
        for code in $sent; do echo "Queued setup log sent. Receipt code: $code"; done
    fi
}

if [[ "${1:-}" == "--is-configured" ]]; then
    if shipping_configured; then exit 0; else exit 1; fi
fi

main "$@" || echo "Setup log send failed." >&2
