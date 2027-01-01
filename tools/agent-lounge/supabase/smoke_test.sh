#!/usr/bin/env bash
# Read-only smoke test for Agent Lounge + shared service_status REST API.
# Required env vars (do NOT hardcode keys or real project URLs):
#   SUPABASE_URL="https://<project-ref>.supabase.co"
#   SUPABASE_ANON_KEY="<anon-or-publishable-key>"
set -euo pipefail

: "${SUPABASE_URL:?Set SUPABASE_URL (e.g. https://<project-ref>.supabase.co)}"
: "${SUPABASE_ANON_KEY:?Set SUPABASE_ANON_KEY}"

BASE="${SUPABASE_URL%/}/rest/v1"
fail=0

check() {
  local name="$1"
  local path="$2"
  local code
  code="$(curl -sS --max-time 30 -o /tmp/sb_smoke.out -w '%{http_code}' \
    -H "apikey: ${SUPABASE_ANON_KEY}" \
    -H "Authorization: Bearer ${SUPABASE_ANON_KEY}" \
    "${BASE}${path}")"
  if [[ "${code}" == "200" ]]; then
    echo "[info] PASS ${name} (HTTP ${code})"
  else
    echo "[error] FAIL ${name} (HTTP ${code}): $(head -c 200 /tmp/sb_smoke.out)"
    fail=1
  fi
}

check "health" "/health?select=id,ok,checked_at"
check "service_status" "/service_status?select=service_name,level,label,checked_at&limit=5"

rm -f /tmp/sb_smoke.out
exit "${fail}"
