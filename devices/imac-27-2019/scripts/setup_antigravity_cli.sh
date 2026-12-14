#!/usr/bin/env bash
# Antigravity CLI(agy) 설치 (공식 배포 매니페스트, 사용자 권한)
# - 공식 설치 스크립트(https://antigravity.google/cli/install.sh)와 같은 매니페스트에서 최신 바이너리를 받아 SHA-512를 확인
# - ~/.local/bin/agy에 두고, 셸 프로필은 건드리지 않도록 `agy install --skip-path --skip-aliases`로 실행
#   (이 장비 규칙: 셸 프로필은 사용자 확인 없이 수정하지 않음. ~/.local/bin은 setup_shell_path가 PATH에 추가함)
# - 로그인·API 키는 설정하지 않음 (첫 실행에서 Google 계정으로 로그인)
# - 이미 설치돼 있으면 건너뜀
# Docs: https://antigravity.google/docs/getting-started/
set -euo pipefail
source "$(dirname "$0")/lib.sh"

PATH="$LOCAL_BIN:$PATH"

if command -v agy >/dev/null 2>&1; then
    skip_done "Antigravity CLI is already installed ($(command -v agy))"
fi

# 공식 설치 스크립트와 같은 매니페스트 (플랫폼별 최신 버전·다운로드 주소·SHA-512)
manifest_base='https://antigravity-cli-auto-updater-974169037036.us-central1.run.app'
case "$(uname -s)" in
    Darwin) os='darwin' ;;
    *) echo "Unsupported operating system: $(uname -s)" >&2; exit 1 ;;
esac
case "$(uname -m)" in
    x86_64|amd64) arch='amd64' ;;
    arm64|aarch64) arch='arm64' ;;
    *) echo "Unsupported architecture: $(uname -m)" >&2; exit 1 ;;
esac

manifest="$(curl -fsSL "$manifest_base/manifests/${os}_${arch}.json")"
# jq 없이 매니페스트에서 값만 꺼냄 (macOS 기본 환경)
json_value() {
    printf '%s\n' "$1" | sed -n 's/.*"'"$2"'"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p'
}
version="$(json_value "$manifest" version)"
url="$(json_value "$manifest" url)"
sha512="$(json_value "$manifest" sha512)"
if [[ -z "$url" || -z "$sha512" ]]; then
    echo "Failed to parse the release manifest from $manifest_base" >&2
    exit 1
fi

tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/antigravity.XXXXXX")"
trap 'rm -rf "$tmp_dir"' EXIT
payload="$tmp_dir/download"
echo "Downloading Antigravity CLI $version"
curl -fsSL "$url" -o "$payload"

actual="$(shasum -a 512 "$payload" | cut -d' ' -f1)"
if [[ "$actual" != "$sha512" ]]; then
    echo "Checksum verification failed for $url" >&2
    exit 1
fi

# 아카이브(tar.gz)면 안의 antigravity 바이너리를, 아니면 받은 파일을 그대로 씀 (공식 설치 스크립트와 같은 구성)
binary="$payload"
case "$url" in
    *.tar.gz*)
        tar -xzf "$payload" -C "$tmp_dir" antigravity
        binary="$tmp_dir/antigravity"
        ;;
esac

mkdir -p "$LOCAL_BIN"
cp "$binary" "$LOCAL_BIN/agy"
chmod +x "$LOCAL_BIN/agy"
# macOS Gatekeeper 격리 속성 제거 (공식 설치 스크립트와 동일)
xattr -d com.apple.quarantine "$LOCAL_BIN/agy" 2>/dev/null || true

# PATH는 setup_shell_path가, 별칭은 쓰지 않으므로 셸 프로필은 수정하지 않음
"$LOCAL_BIN/agy" install --skip-path --skip-aliases \
    || echo "Warning: agy install did not finish (the binary is installed)" >&2

agy --version
echo "Antigravity CLI setup done: run 'agy' in a new terminal"
