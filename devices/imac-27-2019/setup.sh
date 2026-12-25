#!/usr/bin/env bash
# 전체 설치 스크립트: modules 목록의 모듈을 순서대로 실행
# 실패한 모듈이 있어도 다음 모듈을 계속 실행하고, 끝에 모듈별 결과(OK / SKIP / FAIL)를 요약함
# 모듈은 이미 설정돼 있으면 종료 코드 3으로 끝나며 SKIP으로 표시됨 (다시 실행하면 실패한 모듈만 다시 설치됨)
# 로그: 저장소 logs/imac-27-2019-<시각>/setup.log
# 사용법: sudo 없이 실행 (macOS 기본 bash 3.2에서도 동작하게 작성)
#   curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/imac-27-2019/setup.sh | bash
set -uo pipefail
# silent-log 공통 로그(log_console). 못 찾으면 기존 echo와 같은 출력으로 폴백해 셋업이 멈추지 않음
if ! declare -F log_console >/dev/null 2>&1; then
    _silent_log_src="${BASH_SOURCE[0]:-}"
    if [[ -n "$_silent_log_src" && -f "$(dirname "$_silent_log_src")/../../tools/silent-log/silent-log.sh" ]]; then
        # shellcheck disable=SC1091
        source "$(dirname "$_silent_log_src")/../../tools/silent-log/silent-log.sh" 2>/dev/null || true
    fi
    if ! declare -F log_console >/dev/null 2>&1; then
        log_console() { printf '%s\n' "${2:-}"; }
    fi
    unset _silent_log_src
fi


# 파일 없이(curl | bash) 실행된 경우: 저장소를 ~/silent_sdk에 받은 뒤(이미 받았으면 git pull),
# 받은 setup.sh로 다시 실행 (저장소 안의 파일을 직접 실행할 때는 이 부분을 지나지 않음)
if [[ ! -f "${BASH_SOURCE[0]:-}" ]]; then
    install_dir="$HOME/silent_sdk"
    # macOS의 /usr/bin/git은 Command Line Tools가 없으면 설치 창만 띄우므로 실제 실행으로 확인
    if ! git --version >/dev/null 2>&1; then
        log_console 'setup' "git not found. Run 'xcode-select --install', then run this command again" >&2
        exit 1
    fi
    if [[ -d "$install_dir/.git" ]]; then
        log_console 'setup' "Updating the repository in $install_dir"
        if ! git -C "$install_dir" pull --ff-only; then
            log_console 'setup' "git pull failed. Continuing with the existing files in $install_dir" >&2
        fi
    elif [[ -e "$install_dir" ]]; then
        # git 저장소가 아닌 같은 이름의 폴더는 지우지 않고 멈춤
        log_console 'setup' "$install_dir exists but is not a git repository. Move or remove it, then run this command again" >&2
        exit 1
    else
        log_console 'setup' "Cloning the repository to $install_dir"
        if ! git clone https://github.com/s1len7/silent_sdk.git "$install_dir"; then
            log_console 'setup' "Failed to clone the repository" >&2
            exit 1
        fi
    fi
    exec bash "$install_dir/devices/imac-27-2019/setup.sh"
fi

device_dir="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$device_dir/../.." && pwd)"
log_dir="$repo/logs/imac-27-2019-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$log_dir"
exec > >(tee -a "$log_dir/setup.log") 2>&1

echo "Computer: $(scutil --get ComputerName 2>/dev/null || hostname) / User: $(whoami)"
echo "OS:       macOS $(sw_vers -productVersion) ($(uname -m))"
echo "Repo:     $repo @ $(git -C "$repo" rev-parse --short HEAD 2>/dev/null || echo unknown)"
echo "Logs:     $log_dir"

# 모듈이 ~/.local/bin의 명령을 바로 쓸 수 있게 함 (새 터미널의 PATH는 setup_shell_path가 설정)
export PATH="$HOME/.local/bin:$PATH"

modules=(
    # 1. OS/사용자 설정 (Discord는 Dock에 넣기 위해 먼저 설치)
    setup_scroll_direction
    setup_hangul_input
    setup_input_source_shortcut
    setup_finder_home
    setup_display_brightness_max
    setup_true_tone_off
    setup_night_shift_off
    setup_vscode_auto_update_off
    # setup_discord
    setup_dock_apps

    # 2. 공통 전제 (npm/CLI 설치에 필요). Bitwarden은 비밀값이 필요한 모듈보다 먼저
    setup_nodejs
    setup_bitwarden_cli
    setup_git
    setup_shell_path

    # 3. 에이전트/CLI
    setup_claude_code
    setup_codex_cli
    setup_opencode
    setup_kilo_cli
    setup_gemini_cli
    setup_cline_cli
    setup_antigravity_cli
    setup_freebuff_cli
    setup_hermes_agent
    setup_kiro_cli

    # 4. 에이전트 스킬/플러그인 (전역 규칙은 각 에이전트 설치 단계 끝에서 lib_agent_rules.sh로 적용)
    setup_superpowers
    setup_ponytail
    setup_anthropic_skills
    setup_claude_code_setup
    setup_fluent_korean
    setup_chrome_devtools_mcp
    setup_context7_mcp
    setup_playwright_mcp
    setup_rea
    setup_graphify
    setup_markitdown
    setup_reason_network
    setup_humanizer
    setup_korean_humanizer
    setup_find_skills
    setup_opencli
    setup_agent_browser

    # 6. 수동 설치와 인증이 필요한 마지막 단계 (모델 연결은 마지막에)
    # setup_tailscale  # 설치 중 sudo 권한을 요구해서 이 장비에서는 쓸 수 없음
    # setup_codyssey_proxy  # 선택: 사용하려면 주석 해제 (setup_codyssey_claude보다 먼저 실행)
    setup_codyssey_claude
)

source "$repo/devices/_shared/run_modules.sh"
run_modules "$device_dir" scripts 24 "${modules[@]}"

# 전체 Setup 끝에 재부팅
# - 모든 모듈이 OK(exit 0)였으면 묻지 않고 자동 재부팅
# - FAIL 또는 SKIP이 하나라도 있으면 재부팅 여부를 물음 (인터랙티브) / 안내만 출력 (비대화형)
if (( run_failed == 0 && run_skipped == 0 )); then
    log_console 'setup' "All modules succeeded. Rebooting to apply changes..."
    osascript -e 'tell application "System Events" to restart' 2>/dev/null || log_console 'setup' "Reboot failed. Please reboot manually."
else
    if [[ -t 0 && -t 1 ]]; then
        read -r -p "Some modules failed or were skipped. Reboot now? [y/N] " reboot_answer || reboot_answer=""
        case "$reboot_answer" in
            [yY]|[yY][eE][sS])
                log_console 'setup' "Rebooting..."
                osascript -e 'tell application "System Events" to restart' 2>/dev/null || log_console 'setup' "Reboot failed. Please reboot manually."
                ;;
            *)
                log_console 'setup' "Skipped reboot. Reboot manually to apply changes that need it (scroll direction, input sources, etc.)."
                ;;
        esac
    else
        log_console 'setup' "Non-interactive session: some modules failed or were skipped. Reboot manually to apply changes that need it."
    fi
fi

# 실패한 모듈이 있으면 종료 코드 1 (자동화가 성공 여부를 판단할 수 있게)
exit $((run_failed > 0))
