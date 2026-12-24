#!/bin/sh
# 새로 추가된 설치 스크립트(setup-*.ps1, setup-*.sh)에 텔레메트리/분석/데이터 제공/광고 차단
# 설정 또는 확인 근거 주석이 없으면 커밋을 막는다.
# 검사 대상: devices/*/scripts/setup-*.ps1, devices/*/scripts/setup-*.sh 신규 추가
# 통과 조건: 파일 내용에 텔레메트리·분석·opt-out·데이터 수집·광고 차단 제어 또는
#           "Telemetry: none / no opt-out" 같은 명시적 확인 주석이 있어야 한다.

PATTERN='telemetry|analytics|opt[-_]?out|do[-_]?not[-_]?track|no[-_]?tracking|usage[-_ ]?data|crash[-_ ]?report|metrics|send[-_ ]?data|ad[-_]?block|advert|sponsored|promo|텔레메트리|데이터.*(수집|제공)|학습.*(설정|중단|OFF)|광고'

fail=0
for f in $(git diff --cached --name-only --diff-filter=A -- 'devices/*/scripts/setup-*.ps1' 'devices/*/scripts/setup-*.sh'); do
    if ! git show ":$f" 2>/dev/null | grep -iqE "$PATTERN"; then
        echo "telemetry/opt-out check missing: $f (disable telemetry/analytics or add a '# Telemetry: <none|opt-out status>' comment)"
        fail=1
    fi
done
exit $fail
