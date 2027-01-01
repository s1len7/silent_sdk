#!/usr/bin/env bash
# silent-oracle-1 전체 셋업: 단계 목록 순서대로 실행
# Telemetry: none
# Ads: none
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]:-$0}")" || exit 1
bash scripts/setup-tailscale.sh
bash scripts/setup-a1-retry.sh
