#!/bin/sh
# 헤드리스 상시 서비스가 silent-tray 감시 목록에서 빠지는 것을 막는 검사.
# 규칙 근거는 루트 AGENTS.md "장비 작업 방식" 절.
# 사용법: check-tray-services.sh [저장소 루트]  (생략하면 현재 폴더)
#
# 검사 대상:
#   1. tools/silent-tray/agent-bridge/*/run*.ps1 실행기가 있는 브리지는
#      tools/silent-tray/tray-config.json의 services나 exemptSources에
#      "source": "tools/silent-tray/agent-bridge/<이름>" 항목이 있어야 한다.
#   2. Register-ScheduledTask로 예약 작업을 등록하는 스크립트의 작업 이름은
#      같은 파일의 services(task)나 exemptTasks에 있어야 한다.
#   3. 트레이가 직접 띄우는 상시 자식 프로세스(ShouldProcess '<파일>' Start)는
#      같은 파일의 services(match)나 exemptProcesses에 있어야 한다.
# 상시 서비스가 아닌 작업은 exemptTasks에 이유와 함께 적어 의도된 제외임을
# 남긴다. 작업 이름은 $taskName 같은 변수 대입과 -TaskName 리터럴에서 읽는다.

root=${1:-.}
config="$root/tools/silent-tray/tray-config.json"
if [ ! -f "$config" ]; then
    echo "tray: $config not found" >&2
    exit 1
fi

fail=0

# 1. Slack 브리지 실행기
for run in "$root"/tools/silent-tray/agent-bridge/*/run*.ps1; do
    [ -f "$run" ] || continue
    dir="agent-bridge/$(basename "$(dirname "$run")")"
    if ! grep -Fq "\"tools/silent-tray/$dir\"" "$config"; then
        echo "tray: tools/silent-tray/$dir has a bridge runner but no entry in tray-config.json (add it to services, or to exemptSources with a reason)" >&2
        fail=1
    fi
done

# 2. 예약 작업 등록 스크립트
task_names=$(
    find "$root/devices" "$root/tools" -name '*.ps1' -not -path '*/tmp/*' 2>/dev/null |
    while IFS= read -r f; do
        grep -lq 'Register-ScheduledTask' "$f" 2>/dev/null || continue
        grep -hoE '\$[A-Za-z]*[Tt]askName[[:space:]]*=[[:space:]]*['\''"][^'\''"]+['\''"]' "$f"
        grep -hoE -- '-TaskName[[:space:]]+['\''"][^'\''"]+['\''"]' "$f"
    done |
    sed -E 's/^[^=]*=[[:space:]]*//; s/^-TaskName[[:space:]]+//; s/^["'\'']//; s/["'\'']$//' |
    grep -v '^\$' |
    sort -u
)
# 파이프 서브셸에서 fail을 잃지 않게 임시 파일로 받는다.
names_file=$(mktemp)
printf '%s\n' "$task_names" > "$names_file"
while IFS= read -r name; do
    [ -n "$name" ] || continue
    if ! grep -Fq "\"$name\"" "$config"; then
        echo "tray: scheduled task '$name' is registered by a setup script but has no entry in tray-config.json (add it to services, or to exemptTasks with a reason)" >&2
        fail=1
    fi
done < "$names_file"
rm -f "$names_file"

# 3. 감시 패턴(match)이 실제 파일 경로 조각인지 검사.
# 폴더 이름을 바꾸고 match를 안 고치면 트레이가 꺼진 것으로 오판한다.
# 외부 설치 프로그램처럼 match 경로가 저장소 밖에 있는 경우는
# tray-config.json의 exemptMatches에 이유와 함께 적어 제외한다.
exempt_matches=$(sed -n '/"exemptMatches"/,/^  ]/p' "$config" |
    grep -oE '"match"[[:space:]]*:[[:space:]]*"[^"]+"' |
    sed -E 's/.*"match"[[:space:]]*:[[:space:]]*"//; s/"$//')
matches=$(grep -oE '"match"[[:space:]]*:[[:space:]]*"[^"]+"' "$config" |
    sed -E 's/.*"match"[[:space:]]*:[[:space:]]*"//; s/"$//')
matches_file=$(mktemp)
printf '%s\n' "$matches" > "$matches_file"
while IFS= read -r m; do
    [ -n "$m" ] || continue
    if printf '%s\n' "$exempt_matches" | grep -Fxq "$m"; then
        continue
    fi
    # 백슬래시 경로 조각은 저장소 안에 그 경로가 실제로 있어야 한다.
    case "$m" in
        *'\\'*)
            rel=$(printf '%s' "$m" | sed 's/\\\\/\//g; s/ .*//')
            if [ ! -e "$root/tools/$rel" ] && [ ! -e "$root/tools/silent-tray/$rel" ] && [ ! -e "$root/$rel" ]; then
                echo "tray: match pattern points to missing path: $m" >&2
                fail=1
            fi
            ;;
    esac
done < "$matches_file"
rm -f "$matches_file"

# 4. 트레이가 직접 띄우는 상시 자식 프로세스.
# 예약 작업도 브리지 실행기도 아닌데 트레이 안에서 폴링 프로세스를 새로
# 만들면 감시 목록에서 빠진다. ShouldProcess '<파일>' Start로 시작하는
# 상시 프로세스는 services(match)나 exemptProcesses(이유 포함)에 있어야 한다.
tray_ps1="$root/tools/silent-tray/platform-windows/tray-status.ps1"
if [ -f "$tray_ps1" ]; then
    starters=$(grep -oE "ShouldProcess\('[^']+', 'Start'\)" "$tray_ps1" |
        sed -E "s/^ShouldProcess\('//; s/', 'Start'\)$//" | sort -u)
    starters_file=$(mktemp)
    printf '%s\n' "$starters" > "$starters_file"
    while IFS= read -r name; do
        [ -n "$name" ] || continue
        if ! grep -Fq "\"$name\"" "$config"; then
            echo "tray: resident process '$name' is started by the tray but has no entry in tray-config.json (add it to services, or to exemptProcesses with a reason)" >&2
            fail=1
        fi
    done < "$starters_file"
    rm -f "$starters_file"
fi

# 5. 메뉴 테마: 서브메뉴(DropDownItems)가 있으면 테마 적용이 드롭다운까지
#    재귀해야 하고, 색상은 실행 환경(OS 빌드)을 감지해 골라야 한다.
#    최상위 항목만 칠하면 서브메뉴 글자가 다크 모드에서 안 읽힌다.
if [ -f "$tray_ps1" ] && grep -Fq 'DropDownItems.Add' "$tray_ps1"; then
    if ! grep -Fq 'HasDropDownItems' "$tray_ps1"; then
        echo "tray: submenu exists but theme does not recurse into DropDownItems (HasDropDownItems check missing)" >&2
        fail=1
    fi
    if ! grep -Fq 'OSVersion.Version.Build' "$tray_ps1"; then
        echo "tray: menu colors must be chosen by detected OS build, not fixed to one Windows version" >&2
        fail=1
    fi
fi

exit $fail
