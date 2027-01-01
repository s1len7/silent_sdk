#!/usr/bin/env bash
# MarkItDown 설치 (Microsoft, uv tool)
# - PDF·오피스 문서를 마크다운으로 바꿔 에이전트에 읽히면 원본을 올릴 때보다 토큰을 아낌
# - pdf/docx/pptx/xlsx 형식만 설치함. [all]은 Azure·음성·유튜브 외부 연동이 함께 들어와 쓰지 않음
# - 0.1.x 베타라 버전을 고정함
# - uv가 없으면 공식 설치 스크립트로 ~/.local/bin에 설치 (sudo 없음)
# Docs: https://github.com/microsoft/markitdown
# - 텔레메트리: MarkItDown 자체에는 없음. 의존성 magika가 쓰는 ONNX Runtime 텔레메트리가
#   기본으로 켜져 있어 ORT_DISABLE_TELEMETRY=1을 ~/.zshrc에 넣어 끔
set -euo pipefail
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

source "$(dirname "$0")/lib.sh"

markitdown_version="0.1.10"
markitdown_package="markitdown[pdf,docx,pptx,xlsx]==$markitdown_version"

PATH="$LOCAL_BIN:$PATH"

set_shell_env ORT_DISABLE_TELEMETRY 1
export ORT_DISABLE_TELEMETRY=1

installed_version=""
if command -v markitdown >/dev/null 2>&1; then
    installed_version="$(markitdown --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1 || true)"
fi

# 버전만으로는 extras 설치를 알 수 없어 uv tool 환경의 패키지를 확인함
extras_ok=1
for pkg in pdfminer mammoth pptx openpyxl; do
    compgen -G "$(uv tool dir 2>/dev/null)/markitdown/lib/*/site-packages/$pkg" >/dev/null || extras_ok=0
done
# ~/.zshrc에서 마지막 값이 이기므로 ORT_DISABLE_TELEMETRY의 최종 값을 확인함
env_ok=0
last_env="$(grep '^export ORT_DISABLE_TELEMETRY=' "$HOME/.zshrc" 2>/dev/null | tail -1 || true)"
[[ "$last_env" == "export ORT_DISABLE_TELEMETRY=1" ]] && env_ok=1
# 새 터미널 PATH에 ~/.local/bin이 있는지 확인함 (setup_shell_path가 보장)
path_ok=0
grep -q '.local/bin' "$HOME/.zshrc" 2>/dev/null && path_ok=1

if [[ "$installed_version" == "$markitdown_version" && "$shell_env_changed" == "0" && "$extras_ok" == "1" && "$env_ok" == "1" && "$path_ok" == "1" ]]; then
    log_console 'setup_markitdown' "MarkItDown $markitdown_version is already installed, skipped"
    exit 3
fi

if [[ "$installed_version" != "$markitdown_version" || "$extras_ok" != "1" ]]; then
    if ! command -v uv >/dev/null 2>&1; then
        log_console 'setup_markitdown' "Installing uv (official installer, ~/.local/bin)"
        curl -LsSf --max-time 60 https://astral.sh/uv/install.sh | sh
        if ! command -v uv >/dev/null 2>&1; then
            log_console 'setup_markitdown' "uv not found after install: $LOCAL_BIN/uv" >&2
            exit 1
        fi
    fi
    log_console 'setup_markitdown' "Installing MarkItDown $markitdown_version (uv tool, $markitdown_package)"
    uv tool install --force "$markitdown_package"
    if ! command -v markitdown >/dev/null 2>&1; then
        log_console 'setup_markitdown' "markitdown not found after install: $LOCAL_BIN/markitdown" >&2
        exit 1
    fi
    installed_version="$(markitdown --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1 || true)"
    if [[ "$installed_version" != "$markitdown_version" || "$extras_ok" != "1" ]]; then
        log_console 'setup_markitdown' "markitdown version is '$installed_version', expected $markitdown_version" >&2
        exit 1
    fi
fi

log_console 'setup_markitdown' "MarkItDown $installed_version setup done"
echo "Use: markitdown <document> -o <output.md>, then give the Markdown to the agent"
echo "Note: scanned PDFs and image/graph-heavy documents still need the original checked"
