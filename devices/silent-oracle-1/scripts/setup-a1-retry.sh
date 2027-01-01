#!/usr/bin/env bash
# Oracle A1(2 OCPU·12GB) 생성 재시도 설정: 5분마다 용량을 조회하고,
# 열리면 silent-oracle-2를 만들어 텔레그램으로 알린 뒤 멈춘다.
# 인증은 Instance Principal을 쓴다. OCI API 키 파일을 두지 않는다.
# 전제: 콘솔에서 Dynamic Group(이 인스턴스만)과 정책(instance-family 관리,
# virtual-network-family·volume-family 사용)이 먼저 설정돼 있어야 한다.
# Telemetry: none (no analytics in this script)
# Ads: none
set -euo pipefail
SKIP_EXIT=3

if ! declare -F log_console >/dev/null 2>&1; then
    # shellcheck source=/dev/null
    if ! source "$(dirname "${BASH_SOURCE[0]:-$0}")/../../../tools/silent-log/silent-log.sh" 2>/dev/null; then
        log_console() { printf '%s\n' "${2:-}"; }
    fi
fi

src_dir="${1:-$(dirname "${BASH_SOURCE[0]:-$0}")/../projects/a1-capacity-alert}"
dest_dir="$HOME/a1-capacity-alert"
cron_line="*/5 * * * * python3 \$HOME/a1-capacity-alert/check_a1_capacity.py --launch >> \$HOME/a1-capacity.log 2>&1"

for file in check_a1_capacity.py silent_log.py; do
  if [ ! -f "$src_dir/$file" ]; then
    log_console 'setup-a1-retry' "FAIL: $src_dir/$file not found"
    exit 1
  fi
done

command -v python3 >/dev/null || { log_console 'setup-a1-retry' "FAIL: python3 not found"; exit 1; }
[ -f "$HOME/.ssh/authorized_keys" ] || { log_console 'setup-a1-retry' "FAIL: $HOME/.ssh/authorized_keys not found"; exit 1; }

# 현재 cron 목록 (임시 파일을 만들지 않고 crontab -l의 오류 문구까지 받는다)
if ! current="$(crontab -l 2>&1)"; then
  if grep -qi 'no crontab' <<< "$current"; then
    current=""
  else
    log_console 'setup-a1-retry' "FAIL: crontab -l failed: $current"
    exit 1
  fi
fi

need_files=0
for file in check_a1_capacity.py silent_log.py; do
  if [ ! -f "$dest_dir/$file" ] || ! cmp -s "$src_dir/$file" "$dest_dir/$file"; then
    need_files=1
  fi
done
need_exec=0
[ -x "$dest_dir/check_a1_capacity.py" ] || need_exec=1
need_cron=0
grep -qF "$cron_line" <<< "$current" || need_cron=1

if [ "$need_files" = 0 ] && [ "$need_exec" = 0 ] && [ "$need_cron" = 0 ]; then
  log_console 'setup-a1-retry' "a1 retry setup is already installed, skipped"
  exit "$SKIP_EXIT"
fi

if [ "$need_files" = 1 ] || [ "$need_exec" = 1 ]; then
  [ -d "$dest_dir" ] || mkdir -p "$dest_dir"
  for file in check_a1_capacity.py silent_log.py; do
    if [ ! -f "$dest_dir/$file" ] || ! cmp -s "$src_dir/$file" "$dest_dir/$file"; then
      cp "$src_dir/$file" "$dest_dir/$file.tmp"
      mv "$dest_dir/$file.tmp" "$dest_dir/$file"
    fi
  done
  chmod +x "$dest_dir/check_a1_capacity.py"
  if [ "$need_files" = 1 ]; then
    python3 -m py_compile "$dest_dir/check_a1_capacity.py"
  fi
fi

if [ "$need_cron" = 1 ]; then
  { grep -v 'check_a1_capacity.py' <<< "$current" || true; echo "$cron_line"; } | crontab -
  log_console 'setup-a1-retry' "cron registered: every 5 minutes"
else
  log_console 'setup-a1-retry' "cron already registered"
fi

log_console 'setup-a1-retry' "installed: $dest_dir/check_a1_capacity.py --launch"
