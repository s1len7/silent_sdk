#!/bin/sh
# 헤드리스 상시 서비스가 silent-hub 감시 목록에서 빠지는 것을 막는 검사.
# 규칙 근거는 .silent/rules/device-and-setup.md §1(장비 작업 방식)과 TOOLS.md.
# 사용법: check-tray-services.sh [저장소 루트]  (생략하면 현재 폴더)
#
# 검사 대상:
#   1. tools/silent-hub/agent-bridge/*/run*.ps1 실행기가 있는 브리지는
#      tools/silent-hub/tray-config.json의 services나 exemptSources에
#      "source": "tools/silent-hub/agent-bridge/<이름>" 항목이 있어야 한다.
#   2. Register-ScheduledTask로 예약 작업을 등록하는 스크립트의 작업 이름은
#      같은 파일의 services(task)나 exemptTasks에 있어야 한다.
#   3. 트레이가 직접 띄우는 상시 자식 프로세스(ShouldProcess '<파일>' Start)는
#      같은 파일의 services(match)나 exemptProcesses에 있어야 한다.
# 상시 서비스가 아닌 작업은 exemptTasks에 이유와 함께 적어 의도된 제외임을
# 남긴다. 작업 이름은 $taskName 같은 변수 대입과 -TaskName 리터럴에서 읽는다.
# 파일마다 grep/sed를 띄우지 않고 find 목록과 설정을 awk 한 번으로 처리한다
# (Windows Git Bash에서 프로세스 기동 비용이 커서).

root=${1:-.}
config="$root/tools/silent-hub/tray-config.json"
if [ ! -f "$config" ]; then
    echo "tray: $config not found" >&2
    exit 1
fi

fail=0
matches_out=$(mktemp)
trap 'rm -f "$matches_out"' EXIT

# 1. 브리지 실행기 + 2. 예약 작업 등록 스크립트.
if ! find "$root/devices" "$root/tools" -name '*.ps1' -not -path '*/tmp/*' 2>/dev/null |
LC_ALL=C awk -v root="$root" -v config="$config" '
    function relof(p,   rel, pre) {
        rel = p
        pre = root
        sub(/[/]+$/, "", pre)
        if (pre == ".") {
            sub(/^[.][/]/, "", rel)
        } else if (substr(rel, 1, length(pre) + 1) == pre "/") {
            rel = substr(rel, length(pre) + 2)
        }
        return rel
    }
    function add_match(line, re,   rest, m, s) {
        rest = line
        while (match(rest, re)) {
            m = substr(rest, RSTART, RLENGTH)
            s = m
            sub(/^[^=]*=[[:space:]]*/, "", s)
            sub(/^-TaskName[[:space:]]+/, "", s)
            if (substr(s, 1, 1) == q || substr(s, 1, 1) == dq) s = substr(s, 2)
            if (substr(s, length(s), 1) == q || substr(s, length(s), 1) == dq) s = substr(s, 1, length(s) - 1)
            if (s != "" && substr(s, 1, 1) != "$") names[s] = 1
            rest = substr(rest, RSTART + RLENGTH)
        }
    }
    BEGIN {
        q = "\047"
        dq = "\042"
        cfgtext = ""
        while ((getline line < config) > 0) cfgtext = cfgtext line "\n"
        close(config)
        qt = "[" dq q "]"
        noq = "[^" dq q "]"
        re1 = "[$][A-Za-z]*[Tt]askName[[:space:]]*=[[:space:]]*" qt noq "+" qt
        re2 = "-TaskName[[:space:]]+" qt noq "+" qt
    }
    {
        p = $0
        if (p == "") next
        rel = relof(p)
        if (rel ~ /^tools\/silent-hub\/agent-bridge\/[^\/]+\/run[^\/]*[.]ps1$/) {
            name = rel
            sub(/^tools\/silent-hub\/agent-bridge\//, "", name)
            sub(/\/.*/, "", name)
            target = "\"tools/silent-hub/agent-bridge/" name "\""
            if (index(cfgtext, target) == 0) {
                runner_msgs[++nrun] = name
                bad = 1
            }
        }
        n = 0
        has_reg = 0
        while ((rc = (getline line < p)) > 0) {
            n++
            if (index(line, "Register-ScheduledTask") > 0) has_reg = 1
            src[n] = line
        }
        close(p)
        if (has_reg) {
            for (i = 1; i <= n; i++) {
                add_match(src[i], re1)
                add_match(src[i], re2)
            }
        }
    }
    END {
        for (i = 1; i <= nrun; i++)
            for (j = i + 1; j <= nrun; j++)
                if (runner_msgs[j] < runner_msgs[i]) { t = runner_msgs[i]; runner_msgs[i] = runner_msgs[j]; runner_msgs[j] = t }
        for (i = 1; i <= nrun; i++)
            print "tray: tools/silent-hub/agent-bridge/" runner_msgs[i] " has a bridge runner but no entry in tray-config.json (add it to services, or to exemptSources with a reason)"
        nm = 0
        for (k in names) if (index(cfgtext, "\"" k "\"") == 0) missing[++nm] = k
        for (i = 1; i <= nm; i++)
            for (j = i + 1; j <= nm; j++)
                if (missing[j] < missing[i]) { t = missing[i]; missing[i] = missing[j]; missing[j] = t }
        for (i = 1; i <= nm; i++) {
            print "tray: scheduled task \047" missing[i] "\047 is registered by a setup script but has no entry in tray-config.json (add it to services, or to exemptTasks with a reason)"
            bad = 1
        }
        exit bad
    }
' >&2
then
    fail=1
fi

# 3. 감시 패턴(match)이 실제 파일 경로 조각인지 검사.
# 폴더 이름을 바꾸고 match를 안 고치면 트레이가 꺼진 것으로 오판한다.
# 외부 설치 프로그램처럼 match 경로가 저장소 밖에 있는 경우는
# tray-config.json의 exemptMatches에 이유와 함께 적어 제외한다.
LC_ALL=C awk -v config="$config" '
    function add_exempt(line,   rest, m, v) {
        rest = line
        while (match(rest, mp)) {
            m = substr(rest, RSTART, RLENGTH)
            rest = substr(rest, RSTART + RLENGTH)
            v = m
            sub(/^"match"[[:space:]]*:[[:space:]]*"/, "", v)
            sub(/"$/, "", v)
            exempt[v] = 1
        }
    }
    BEGIN {
        mp = "\"match\"[[:space:]]*:[[:space:]]*\"[^\"]+\""
        nc = 0
        while ((getline line < config) > 0) {
            nc++
            cfg[nc] = line
        }
        close(config)
        in_ex = 0
        for (i = 1; i <= nc; i++) {
            line = cfg[i]
            if (!in_ex) {
                if (line ~ /"exemptMatches"/) {
                    add_exempt(line)
                    if (line ~ /^  ]/) in_ex = 0
                    else in_ex = 1
                }
            } else {
                add_exempt(line)
                if (line ~ /^  ]/) in_ex = 0
            }
        }
        for (i = 1; i <= nc; i++) {
            rest = cfg[i]
            while (match(rest, mp)) {
                m = substr(rest, RSTART, RLENGTH)
                rest = substr(rest, RSTART + RLENGTH)
                v = m
                sub(/^"match"[[:space:]]*:[[:space:]]*"/, "", v)
                sub(/"$/, "", v)
                if ((v in exempt) || index(v, "\\") == 0) continue
                rel = v
                gsub(/\\\\/, "/", rel)
                sub(/ .*/, "", rel)
                print rel
                print v
            }
        }
    }
' > "$matches_out"

while IFS= read -r rel && IFS= read -r m; do
    [ -n "$rel" ] || continue
    if [ ! -e "$root/tools/$rel" ] && [ ! -e "$root/tools/silent-hub/$rel" ] && [ ! -e "$root/$rel" ]; then
        echo "tray: match pattern points to missing path: $m" >&2
        fail=1
    fi
done < "$matches_out"

# 4. 트레이가 직접 띄우는 상시 자식 프로세스.
# 예약 작업도 브리지 실행기도 아닌데 트레이 안에서 폴링 프로세스를 새로
# 만들면 감시 목록에서 빠진다. ShouldProcess '<파일>' Start로 시작하는
# 상시 프로세스는 services(match)나 exemptProcesses(이유 포함)에 있어야 한다.
# 5. 메뉴 테마: 서브메뉴(DropDownItems)가 있으면 테마 적용이 드롭다운까지
#    재귀해야 하고, 색상은 실행 환경(OS 빌드)을 감지해 골라야 한다.
#    최상위 항목만 칠하면 서브메뉴 글자가 다크 모드에서 안 읽힌다.
tray_ps1="$root/tools/silent-hub/platform-windows/tray-status.ps1"
if [ -f "$tray_ps1" ]; then
    if ! LC_ALL=C awk -v config="$config" -v tray="$tray_ps1" '
        function add_name(line,   rest, m, v) {
            rest = line
            while (match(rest, sp)) {
                m = substr(rest, RSTART, RLENGTH)
                rest = substr(rest, RSTART + RLENGTH)
                v = substr(m, 16, length(m) - 26)
                names[v] = 1
            }
        }
        BEGIN {
            q = "\047"
            sp = "ShouldProcess[(]" q "[^" q "]+" q ", " q "Start" q "[)]"
            cfgtext = ""
            while ((getline line < config) > 0) cfgtext = cfgtext line "\n"
            close(config)
            has_drop = 0
            has_rec = 0
            has_build = 0
            while ((getline line < tray) > 0) {
                add_name(line)
                if (index(line, "DropDownItems.Add") > 0) has_drop = 1
                if (index(line, "HasDropDownItems") > 0) has_rec = 1
                if (index(line, "OSVersion.Version.Build") > 0) has_build = 1
            }
            close(tray)
            nm = 0
            for (k in names) if (index(cfgtext, "\"" k "\"") == 0) missing[++nm] = k
            for (i = 1; i <= nm; i++)
                for (j = i + 1; j <= nm; j++)
                    if (missing[j] < missing[i]) { t = missing[i]; missing[i] = missing[j]; missing[j] = t }
            for (i = 1; i <= nm; i++) {
                print "tray: resident process \047" missing[i] "\047 is started by the tray but has no entry in tray-config.json (add it to services, or to exemptProcesses with a reason)"
                bad = 1
            }
            if (has_drop) {
                if (!has_rec) {
                    print "tray: submenu exists but theme does not recurse into DropDownItems (HasDropDownItems check missing)"
                    bad = 1
                }
                if (!has_build) {
                    print "tray: menu colors must be chosen by detected OS build, not fixed to one Windows version"
                    bad = 1
                }
            }
            exit bad
        }
    ' >&2
    then
        fail=1
    fi
fi

exit $fail
