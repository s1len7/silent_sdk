#!/usr/bin/env bash
# setup 진입점이 source해서 run_modules로 모듈을 순서대로 실행하는 공통 함수
# - 모듈이 실패해도 다음 모듈을 계속 실행하고, 끝에 모듈별 결과(OK / SKIP / FAIL)를 요약함
# - 모듈은 이미 설정돼 있으면 종료 코드 3으로 끝나며 SKIP으로 표시됨
# - run_modules <device_dir> <modules_dir> <summary_width> <entry...>
#   entry에 '/'가 있으면 <device_dir>/<entry>.sh (예: pi5가 pi4-display 공통 모듈을 쓸 때)
#   없으면 <device_dir>/<modules_dir>/<entry>.sh
# - 실행 후 run_failed(실패 수), run_skipped(SKIP 수)를 남김 (진입점이 재부팅 판단 등에 사용)

# 로그 형식 함수는 tools/silent-log/silent-log.sh가 원본이다 (설계: docs/architecture/setup-log-format.md)
# 라이브러리를 못 찾으면 셋업을 멈추지 않고 콘솔 출력만으로 계속한다.
# shellcheck source=tools/silent-log/silent-log.sh
if ! source "$(dirname "${BASH_SOURCE[0]}")/../../tools/silent-log/silent-log.sh" 2>/dev/null; then
    echo "[warn] log library not found; continuing with console output only" >&2
    log_console() { printf '[%s] %s\n' "${1:-}" "${2:-}"; }
    log_step_start() { echo; log_console "${1:-}" "started"; }
    log_step_finish() { log_console "${1:-}" "${2:-} (${3:-0}s)"; }
    log_setup_summary() { :; }
fi

run_modules() {
    local device_dir="$1" modules_dir="$2" width="$3"
    shift 3
    local summary=() failed=0 skipped=0 entry name module code result start failed_names=()
    # 지난 실행에서 못 보낸 셋업 로그가 있으면 먼저 재전송한다.
    # 로그 전송은 opt-in이라 설정이 없으면 아무 것도 하지 않는다.
    local shared_dir shipper; shared_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../devices/_shared" && pwd)"
    shipper="$shared_dir/setup_log_shipper.sh"
    if [[ -f "$shipper" ]] && bash "$shipper" --is-configured; then
        bash "$shipper" --retry-only || true
    fi
    for entry in "$@"; do
        if [[ "$entry" == */* ]]; then
            name="$(basename "$entry")"
            module="$device_dir/$entry.sh"
        else
            name="$entry"
            module="$device_dir/$modules_dir/$entry.sh"
        fi
        log_step_start "$name"
        start=$SECONDS
        if [[ -f "$module" ]]; then
            bash "$module"
            code=$?
        else
            echo "Module not found: $module" >&2
            code=127
        fi
        case $code in
            0) result=OK ;;
            3) result=SKIP; skipped=$((skipped + 1)) ;;
            *) result="FAIL (exit $code)"; failed=$((failed + 1)); failed_names+=("$name") ;;
        esac
        local seconds=$((SECONDS - start))
        log_step_finish "$name" "$result" "$seconds"
        summary+=("$(printf '%-*s %s (%ss)' "$width" "$name" "$result" "$seconds")")
    done

    echo
    log_console setup "summary total=${#summary[@]} ok=$((${#summary[@]} - skipped - failed)) skipped=$skipped failed=$failed"
    printf '%s\n' "${summary[@]}"
    if (( failed )); then
        echo "$failed of ${#summary[@]} modules failed. See the log, then run the setup again (finished modules are skipped)."
    else
        echo "All ${#summary[@]} modules succeeded or were already set up."
    fi
    # log_dir는 진입점이 설정한다.
    # shellcheck disable=SC2154
    echo "Log: $log_dir/setup.log"
    log_setup_summary "${#summary[@]}" "$skipped" "$failed"

    # 실패한 모듈이 있으면 opt-in 설정이 있을 때만 로그를 전송한다
    # (설계: docs/architecture/setup-log-reporting.md). 설정이 없으면 로컬 로그만 남긴다.
    if [[ -f "$shipper" ]] && bash "$shipper" --is-configured; then
        if (( failed )); then
            local joined; joined=$(IFS=,; echo "${failed_names[*]}")
            bash "$shipper" --log-dir "$log_dir" \
                --device "$(basename "$device_dir")" --failed "$joined" || true
        elif [[ -t 0 ]]; then
            # No failures: ask before sending the log bundle (default no).
            local answer=""
            read -r -p "Send the setup log? (y/N) " answer || answer=""
            if [[ "$answer" == [yY]* ]]; then
                bash "$shipper" --log-dir "$log_dir" \
                    --device "$(basename "$device_dir")" --failed "" || true
            fi
        fi
    fi

    # 진입점이 재부팅 판단 등에 읽는 값이라 여기서 쓰지 않는다.
    # shellcheck disable=SC2034
    run_failed=$failed
    # shellcheck disable=SC2034
    run_skipped=$skipped
}
