#!/usr/bin/env bash
# silent-hub submodule: connect an Android phone with scrcpy (macOS and Linux).
# Discover wireless debugging over mDNS, plus USB-attached phones, pair when
# needed, connect with adb, and open a scrcpy window for each phone.
#
# The phone needs developer options > wireless debugging on, on the same
# Wi-Fi as this computer. First time only: open "Pair device with pairing
# code" on the phone and type the 6-digit code when asked; after that
# the pairing is remembered and connecting needs no code.
#
# Examples:
#   ./connect-scrcpy.sh                               # every phone (wireless + USB)
#   ./connect-scrcpy.sh --serial R3KL                 # every phone whose serial
#                                                     # contains R3KL (any length,
#                                                     # use enough to tell phones apart)
#   ./connect-scrcpy.sh --serial R3KL,R5CM            # any listed substring matches
#   ./connect-scrcpy.sh --serial R3KL --serial R5CM   # same, repeated option
#   ./connect-scrcpy.sh --serial R3KL --name my-phone # one phone, window title
#   ./connect-scrcpy.sh --list                        # detected phones as JSON, no window
# Mouse: right click = back, middle click = home.

set -euo pipefail

script_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)

# Use the shared silent-log console format when the silent-log module is
# beside this script; keep a minimal fallback so the script also works on
# its own.
log_console() {
    printf '%s [%s][%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "${SILENT_LOG_APP:-silent_sdk}" "$1" "$2"
}
silent_log="$script_dir/../../silent-log/silent-log.sh"
if [ -f "$silent_log" ]; then
    # shellcheck source=../../silent-log/silent-log.sh
    # shellcheck disable=SC1090
    . "$silent_log"
fi

usage() {
    cat <<'EOF'
Usage: connect-scrcpy.sh [options]

  (no options)          Connect every detected phone (wireless mDNS + USB).
  --serial <substring>  Select phones whose mDNS name (wireless) or serial (USB)
                        contains the substring. Accepts comma-separated values
                        and may be repeated. Matching ignores case.
  --name <title>        Window title when exactly one phone is selected.
  --list                Print detected phones (after --serial filtering) as a
                        JSON array and exit without connecting or opening windows.
  -h, --help            Show this help.

Examples:
  connect-scrcpy.sh
  connect-scrcpy.sh --serial R3KL,R5CM
  connect-scrcpy.sh --serial R3KL --serial R5CM
  connect-scrcpy.sh --serial R3KL --name my-phone
  connect-scrcpy.sh --list
EOF
}

trim() {
    local value=$1
    value=${value#"${value%%[![:space:]]*}"}
    value=${value%"${value##*[![:space:]]}"}
    printf '%s' "$value"
}

lower() {
    printf '%s' "$1" | tr '[:upper:]' '[:lower:]'
}

json_escape() {
    local value=$1
    value=${value//\\/\\\\}
    value=${value//\"/\\\"}
    value=${value//$'\t'/\\t}
    value=${value//$'\n'/\\n}
    value=${value//$'\r'/\\r}
    printf '%s' "$value"
}

serial_args=()
name=""
list_only=0

while [ "$#" -gt 0 ]; do
    case "$1" in
        --serial)
            if [ "$#" -lt 2 ]; then
                printf 'connect-scrcpy: --serial requires a value\n' >&2
                exit 2
            fi
            serial_args+=("$2")
            shift 2
            ;;
        --serial=*)
            serial_args+=("${1#--serial=}")
            shift
            ;;
        --name)
            if [ "$#" -lt 2 ]; then
                printf 'connect-scrcpy: --name requires a value\n' >&2
                exit 2
            fi
            name=$2
            shift 2
            ;;
        --name=*)
            name=${1#--name=}
            shift
            ;;
        --list)
            list_only=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            printf 'connect-scrcpy: unknown option: %s\n' "$1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

# --serial takes substrings: comma-separated in one value or repeated. A
# phone matches when any substring is part of its serial (mDNS name for
# wireless, serial number for USB).
patterns=()
pattern_keys=()
if [ "${#serial_args[@]}" -gt 0 ]; then
    for item in "${serial_args[@]}"; do
        remaining=$item
        while :; do
            part=${remaining%%,*}
            trimmed=$(trim "$part")
            if [ -n "$trimmed" ]; then
                patterns+=("$trimmed")
                key=$(lower "$trimmed")
                pattern_keys+=("$key")
            fi
            case "$remaining" in
                *,*) remaining=${remaining#*,} ;;
                *) break ;;
            esac
        done
    done
fi

adb=$(command -v adb || true)
if [ -z "$adb" ]; then
    printf 'adb not found. Install Android platform-tools first (macOS: brew install android-platform-tools; Debian/Ubuntu: sudo apt install adb)\n' >&2
    exit 1
fi

scrcpy=""
if [ "$list_only" -eq 0 ]; then
    scrcpy=$(command -v scrcpy || true)
    if [ -z "$scrcpy" ]; then
        printf 'adb or scrcpy not found. Install scrcpy first (macOS: brew install scrcpy; Debian/Ubuntu: sudo apt install scrcpy)\n' >&2
        exit 1
    fi
fi

run_adb() {
    "$adb" "$@" 2>&1 || true
}

mdns_guids=()
mdns_kinds=()
mdns_addresses=()

parse_mdns() {
    local raw=$1
    local line re
    re='^([^[:space:]]+)[[:space:]]+(_adb-tls-(connect|pairing)\._tcp)[[:space:]]+([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+:[0-9]+)'
    while IFS= read -r line; do
        [ -n "$line" ] || continue
        if [[ $line =~ $re ]]; then
            mdns_guids+=("${BASH_REMATCH[1]}")
            mdns_kinds+=("${BASH_REMATCH[3]}")
            mdns_addresses+=("${BASH_REMATCH[4]}")
        fi
    done <<< "$raw"
}

device_serials=()
device_states=()

parse_devices() {
    local raw=$1
    local line re
    re='^([^[:space:]*][^[:space:]]*)[[:space:]]+([^[:space:]]+)'
    while IFS= read -r line; do
        [ -n "$line" ] || continue
        case "$line" in
            "List of devices"*) continue ;;
        esac
        if [[ $line =~ $re ]]; then
            device_serials+=("${BASH_REMATCH[1]}")
            device_states+=("${BASH_REMATCH[2]}")
        fi
    done <<< "$raw"
}

# Print the adb serial currently in "device" state matching the target
# name (mDNS service name for wireless) or the alternate address (ip:port).
# Wireless debugging can be listed by adb under either form: auto-connect
# uses the mDNS name while "adb connect ip:port" uses the address.
adb_connected_serial() {
    local target=$1
    local alternate=${2:-}
    local target_key alternate_key raw line re serial state serial_key
    target_key=$(lower "$target")
    alternate_key=$(lower "$alternate")
    raw=$(run_adb devices)
    re='^([^[:space:]*][^[:space:]]*)[[:space:]]+([^[:space:]]+)'
    while IFS= read -r line; do
        [ -n "$line" ] || continue
        case "$line" in
            "List of devices"*) continue ;;
        esac
        if [[ $line =~ $re ]]; then
            serial=${BASH_REMATCH[1]}
            state=$(lower "${BASH_REMATCH[2]}")
            [ "$state" = "device" ] || continue
            serial_key=$(lower "$serial")
            if [ "$serial_key" = "$target_key" ]; then
                printf '%s' "$serial"
                return 0
            fi
            if [ -n "$alternate_key" ] && [ "$serial_key" = "$alternate_key" ]; then
                printf '%s' "$serial"
                return 0
            fi
        fi
    done <<< "$raw"
    return 1
}

is_adb_connected() {
    adb_connected_serial "$1" "${2:-}" >/dev/null
}

scrcpy_running_pid() {
    local line pid args target
    [ "$#" -gt 0 ] || return 1
    command -v ps >/dev/null 2>&1 || return 1
    while IFS= read -r line; do
        [ -n "$line" ] || continue
        pid=${line%%[[:space:]]*}
        args=${line#"$pid"}
        args=${args#"${args%%[![:space:]]*}"}
        case "$args" in
            scrcpy|scrcpy\ *|*/scrcpy|*/scrcpy\ *) ;;
            *) continue ;;
        esac
        for target in "$@"; do
            [ -n "$target" ] || continue
            case "$args" in
                *"$target"*) printf '%s\n' "$pid"; return 0 ;;
            esac
        done
    done < <(ps -eo pid=,args= 2>/dev/null || true)
    return 1
}

adb_target_for() {
    if [ "$2" = "usb" ]; then
        printf '%s' "$3"
    else
        printf '%s._adb-tls-connect._tcp' "$1"
    fi
}

# Discover every phone: wireless-debugging services from mDNS and
# USB-attached adb devices. Wireless phones never hide USB phones.
mdns_raw=$(run_adb mdns services)
parse_mdns "$mdns_raw"

wireless_guids=()
wireless_addresses=()
seen_wireless=" "
count=${#mdns_guids[@]}
for (( i = 0; i < count; i++ )); do
    if [ "${mdns_kinds[$i]}" != "connect" ]; then
        continue
    fi
    guid=${mdns_guids[$i]}
    key=$(lower "$guid")
    case "$seen_wireless" in
        *" $key "*) continue ;;
    esac
    seen_wireless="$seen_wireless$key "
    wireless_guids+=("$guid")
    wireless_addresses+=("${mdns_addresses[$i]}")
done

devices_raw=$(run_adb devices)
parse_devices "$devices_raw"

usb_serials=()
seen_usb=" "
count=${#device_serials[@]}
for (( i = 0; i < count; i++ )); do
    if [ "$(lower "${device_states[$i]}")" != "device" ]; then
        continue
    fi
    serial=${device_serials[$i]}
    # ip:port and mDNS names (already covered above) contain ':' or '.'
    case "$serial" in
        *:*|*.*) continue ;;
    esac
    key=$(lower "$serial")
    case "$seen_usb" in
        *" $key "*) continue ;;
    esac
    seen_usb="$seen_usb$key "
    already_wireless=0
    count_wireless=${#wireless_guids[@]}
    for (( j = 0; j < count_wireless; j++ )); do
        wireless_key=$(lower "${wireless_guids[$j]}")
        case "$wireless_key" in
            *"$key"*) already_wireless=1; break ;;
        esac
    done
    if [ "$already_wireless" -eq 1 ]; then
        continue
    fi
    usb_serials+=("$serial")
done

target_guids=()
target_kinds=()
target_addresses=()
count=${#wireless_guids[@]}
for (( i = 0; i < count; i++ )); do
    target_guids+=("${wireless_guids[$i]}")
    target_kinds+=("wireless")
    target_addresses+=("${wireless_addresses[$i]}")
done
count=${#usb_serials[@]}
for (( i = 0; i < count; i++ )); do
    target_guids+=("${usb_serials[$i]}")
    target_kinds+=("usb")
    target_addresses+=("${usb_serials[$i]}")
done

sel_guids=()
sel_kinds=()
sel_addresses=()
count=${#target_guids[@]}
for (( i = 0; i < count; i++ )); do
    guid=${target_guids[$i]}
    keep=0
    if [ "${#pattern_keys[@]}" -eq 0 ]; then
        keep=1
    else
        guid_key=$(lower "$guid")
        count_patterns=${#pattern_keys[@]}
        for (( j = 0; j < count_patterns; j++ )); do
            case "$guid_key" in
                *"${pattern_keys[$j]}"*) keep=1; break ;;
            esac
        done
    fi
    if [ "$keep" -eq 1 ]; then
        sel_guids+=("$guid")
        sel_kinds+=("${target_kinds[$i]}")
        sel_addresses+=("${target_addresses[$i]}")
    fi
done

# --list prints the detected phones (after --serial filtering) as JSON
# and exits without connecting or opening a window, so callers can
# inspect what is there before choosing.
if [ "$list_only" -eq 1 ]; then
    count=${#sel_guids[@]}
    if [ "$count" -eq 0 ]; then
        printf '[]\n'
        exit 0
    fi
    printf '[\n'
    last=$((count - 1))
    for (( i = 0; i < count; i++ )); do
        guid=${sel_guids[$i]}
        kind=${sel_kinds[$i]}
        address=${sel_addresses[$i]}
        adb_target=$(adb_target_for "$guid" "$kind" "$address")
        alternate=""
        if [ "$kind" != "usb" ]; then
            alternate=$address
        fi
        if [ "$kind" = "usb" ] || adb_connected_serial "$adb_target" "$alternate" >/dev/null; then
            connected=true
        else
            connected=false
        fi
        if scrcpy_running_pid "$adb_target" "$address" >/dev/null; then
            running=true
        else
            running=false
        fi
        printf '  {\n'
        printf '    "serial": "%s",\n' "$(json_escape "$guid")"
        printf '    "kind": "%s",\n' "$(json_escape "$kind")"
        printf '    "address": "%s",\n' "$(json_escape "$address")"
        printf '    "adbTarget": "%s",\n' "$(json_escape "$adb_target")"
        printf '    "connected": %s,\n' "$connected"
        printf '    "scrcpyRunning": %s\n' "$running"
        if [ "$i" -eq "$last" ]; then
            printf '  }\n'
        else
            printf '  },\n'
        fi
    done
    printf ']\n'
    exit 0
fi

if [ "${#sel_guids[@]}" -eq 0 ]; then
    if [ "${#target_guids[@]}" -eq 0 ]; then
        printf 'No phone found. Turn on wireless debugging on the phone (same Wi-Fi as this PC) or connect it by USB, then run again\n' >&2
    else
        detected=""
        count=${#target_guids[@]}
        for (( i = 0; i < count; i++ )); do
            if [ -n "$detected" ]; then
                detected="$detected, "
            fi
            detected="$detected${target_guids[$i]}"
        done
        pattern_list=""
        count=${#patterns[@]}
        for (( i = 0; i < count; i++ )); do
            if [ -n "$pattern_list" ]; then
                pattern_list="$pattern_list, "
            fi
            pattern_list="$pattern_list${patterns[$i]}"
        done
        printf 'No phone matched --serial %s. Detected: %s\n' "$pattern_list" "$detected" >&2
    fi
    exit 1
fi

last_error=""

connect_target() {
    local guid=$1
    local kind=$2
    local address=$3
    local adb_target guid_key model title out pairing_addr code running
    local count i

    adb_target=$(adb_target_for "$guid" "$kind" "$address")
    guid_key=$(lower "$guid")
    alternate=""
    if [ "$kind" != "usb" ]; then
        alternate=$address
    fi
    connected_serial=""

    if ! is_adb_connected "$adb_target" "$alternate"; then
        if [ "$kind" = "usb" ]; then
            last_error="USB phone $guid is not available over adb"
            return 1
        fi
        log_console 'connect-scrcpy' "Connecting $guid at $address"
        run_adb connect "$address" >/dev/null
        connected_serial=$(adb_connected_serial "$adb_target" "$alternate" || true)
    else
        connected_serial=$(adb_connected_serial "$adb_target" "$alternate" || true)
    fi

    if [ -z "$connected_serial" ]; then
        # Not paired with this computer yet: the phone must show the pairing
        # dialog, which broadcasts a pairing service with the same guid.
        pairing_addr=""
        count=${#mdns_guids[@]}
        for (( i = 0; i < count; i++ )); do
            if [ "${mdns_kinds[$i]}" = "pairing" ] && [ "$(lower "${mdns_guids[$i]}")" = "$guid_key" ]; then
                pairing_addr=${mdns_addresses[$i]}
                break
            fi
        done
        if [ -z "$pairing_addr" ]; then
            last_error="Phone $guid is not paired with this PC. On the phone open wireless debugging > Pair device with pairing code, keep that screen open, and run this script again"
            return 1
        fi
        if [ ! -t 0 ]; then
            last_error="Phone $guid needs pairing, but there is no terminal to type the code in. Run this script in an interactive terminal once"
            return 1
        fi
        printf 'Pairing code shown on the phone for %s: ' "$guid" >&2
        code=""
        if ! IFS= read -r code; then
            code=""
        fi
        code=$(trim "$code")
        out=$(run_adb pair "$pairing_addr" "$code")
        case "$out" in
            *"Successfully paired"*) ;;
            *)
                last_error="Pairing failed: $out"
                return 1
                ;;
        esac
        log_console 'connect-scrcpy' "Paired $guid"
        run_adb connect "$address" >/dev/null
        connected_serial=$(adb_connected_serial "$adb_target" "$alternate" || true)
        if [ -z "$connected_serial" ]; then
            last_error="Paired, but connecting to $address still failed. Check the phone screen for an allow prompt and run again"
            return 1
        fi
    fi
    # Drive the exact adb entry that is attached (mDNS name or ip:port).
    adb_target=$connected_serial

    model=$(run_adb -s "$adb_target" shell getprop ro.product.model)
    model=$(trim "$model")
    if [ -n "$name" ] && [ "${#sel_guids[@]}" -eq 1 ]; then
        title=$name
    elif [ -n "$model" ]; then
        title=$model
    else
        title=$guid
    fi

    # Hide the on-screen keyboard while the physical (uhid) keyboard
    # is attached: with it shown, every keystroke raises/lowers the
    # soft keyboard and the layout shakes. This setting only applies
    # while a hardware keyboard is connected, so the phone keyboard
    # still appears when scrcpy is disconnected.
    run_adb -s "$adb_target" shell settings put secure show_ime_with_hard_keyboard 0 >/dev/null

    if running=$(scrcpy_running_pid "$adb_target"); then
        log_console 'connect-scrcpy' "scrcpy for $title is already running (pid $running), skipped"
        return 0
    fi

    # --stay-awake: keep the phone screen on while plugged in, so an
    # idle screen timeout does not drop the wireless connection
    # --keyboard=uhid: simulate a physical keyboard so Korean IME input
    # works; the default sdk mode drops Hangul composition. The phone
    # physical-keyboard layout must be set to Korean once (Alt+k in the
    # scrcpy window opens that settings page).
    # Android 9 and older deny shell access to /dev/uhid (scrcpy stops
    # with UhidManager.open EACCES), so those phones use SDK input; audio
    # forwarding needs Android 11 (API 30). Unknown version keeps the
    # existing UHID default.
    sdk=$(run_adb -s "$adb_target" shell getprop ro.build.version.sdk)
    sdk=$(trim "$sdk")
    scrcpy_args=(-s "$adb_target" --stay-awake)
    if [[ $sdk =~ ^[0-9]+$ ]] && [ "$sdk" -lt 29 ]; then
        scrcpy_args+=(--keyboard=sdk --mouse=sdk)
        log_console 'connect-scrcpy' "Android API $sdk: using --keyboard=sdk --mouse=sdk (UHID needs API 29+)"
    else
        scrcpy_args+=(--keyboard=uhid)
    fi
    if [[ $sdk =~ ^[0-9]+$ ]] && [ "$sdk" -lt 30 ]; then
        scrcpy_args+=(--no-audio)
    fi
    scrcpy_args+=(--window-title "$title")
    "$scrcpy" "${scrcpy_args[@]}" >/dev/null 2>&1 < /dev/null &
    log_console 'connect-scrcpy' "scrcpy window opened for $title ($adb_target)"
    return 0
}

failures=""
count=${#sel_guids[@]}
for (( i = 0; i < count; i++ )); do
    guid=${sel_guids[$i]}
    kind=${sel_kinds[$i]}
    address=${sel_addresses[$i]}
    # One phone failing (e.g. not paired yet) must not block the others.
    if ! connect_target "$guid" "$kind" "$address"; then
        log_console 'connect-scrcpy' "Failed for $guid: $last_error"
        if [ -n "$failures" ]; then
            failures="$failures; $guid: $last_error"
        else
            failures="$guid: $last_error"
        fi
    fi
done

if [ -n "$failures" ]; then
    printf '%s\n' "$failures" >&2
    exit 1
fi
exit 0
