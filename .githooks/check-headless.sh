#!/bin/sh
# 장비에서 콘솔 창을 띄우는 실행 패턴을 막는 검사.
# 규칙 근거는 루트 AGENTS.md "장비 작업 방식" 절.
# 사용법: check-headless.sh <파일>...  (.ps1/.py/.bat/.cmd)
# 의도된 예외는 해당 줄이나 바로 윗줄에 `headless-ok: <이유>` 주석을 단다.
#
# 막는 패턴:
#   1. CREATE_NEW_CONSOLE (Python 등에서 새 콘솔 할당)
#   2. -WindowStyle Hidden 단독 사용 (--headless 없이 쓰면 잠깐 창이 뜰 수 있음)
#   3. Start-Process로 powershell/pwsh/cmd를 직접 띄우는 경우와
#      conhost를 --headless 없이 띄우는 경우
#      (-Verb RunAs는 사용자가 직접 실행하는 관리자 승격이라 제외.
#       wt.exe는 숨김으로도 창이 생기므로 항상 막는다.)
#   4. 예약 작업 액션이 powershell.exe/pwsh를 직접 가리키는 경우와
#      conhost를 --headless 없이 가리키는 경우
#      (인자가 변수면 내용을 알 수 없어 검사하지 않는다.)
#   5. schtasks /tr에 powershell을 conhost.exe --headless 없이 넣는 경우
#   7. .py에서 subprocess 등으로 powershell/pwsh/cmd를 CREATE_NO_WINDOW 없이 띄우는 경우
#   6. .bat/.cmd의 start로 powershell/cmd/wt를 새 창으로 여는 경우
#      (/b는 같은 콘솔이라 제외, start 바로 뒤가 conhost(.exe) --headless면 창 없이 분리 실행이라 제외)

fail=0
for f in "$@"; do
    case "$f" in
        *.ps1|*.py|*.bat|*.cmd) ;;
        *) continue ;;
    esac
    [ -f "$f" ] || continue
    awk -v file="$f" '
        function flush(   low) {
            if (buf == "") return
            low = tolower(buf)
            gsub(/"/, "", low)
            gsub(sprintf("%c", 39), "", low)
            # 주석 줄과 예외 표식은 검사하지 않는다.
            if (low ~ /^[[:space:]]*(#|::|rem[[:space:]])/) { buf = ""; return }
            if (low ~ /headless-ok:/ || prev ~ /headless-ok:/) { buf = ""; return }
            headless = (low ~ /--headless/)
            if (low ~ /create_new_console/) {
                printf "headless: %s:%d: CREATE_NEW_CONSOLE allocates a console window\n", file, start
                bad = 1
            } else if (file ~ /\.py$/ && low ~ /(subprocess\.|popen|os\.system|os\.popen)/ && low ~ /((powershell|pwsh)(\.exe)?([[:space:],\]]|$)|cmd\.exe|cmd[[:space:]]+\/[ck]([[:space:]]|$))/ && low !~ /create_no_window/ && low !~ /0x08000000/) {
                printf "headless: %s:%d: python subprocess console without CREATE_NO_WINDOW\n", file, start
                bad = 1
            } else if (low ~ /-windowstyle[[:space:]:]+hidden/ && !headless) {
                printf "headless: %s:%d: -WindowStyle Hidden alone can still flash a window (use conhost.exe --headless)\n", file, start
                bad = 1
            } else if (low ~ /start-process[[:space:]]+(-filepath[[:space:]]+)?(powershell|pwsh|cmd|conhost|wt)(\.exe)?([[:space:]]|$)/) {
                if (low ~ /start-process[[:space:]]+(-filepath[[:space:]]+)?wt(\.exe)?([[:space:]]|$)/) {
                    printf "headless: %s:%d: Start-Process wt.exe always opens a window\n", file, start
                    bad = 1
                } else if (low ~ /start-process[[:space:]]+(-filepath[[:space:]]+)?conhost(\.exe)?([[:space:]]|$)/) {
                    if (!headless) {
                        printf "headless: %s:%d: Start-Process conhost without --headless\n", file, start
                        bad = 1
                    }
                } else if (low !~ /-verb[[:space:]]+runas/) {
                    printf "headless: %s:%d: Start-Process console directly (use conhost.exe --headless)\n", file, start
                    bad = 1
                }
            } else if (low ~ /new-scheduledtaskaction/ && low ~ /-execute[[:space:]]+(powershell|pwsh|conhost)(\.exe)?/) {
                if (low ~ /-execute[[:space:]]+(powershell|pwsh)(\.exe)?/) {
                    printf "headless: %s:%d: scheduled task runs powershell directly (use conhost.exe --headless)\n", file, start
                    bad = 1
                } else if (!headless && low !~ /-argument[[:space:]]+\$/) {
                    printf "headless: %s:%d: scheduled task runs conhost without --headless\n", file, start
                    bad = 1
                }
            } else if (low ~ /schtasks/ && low ~ /(powershell|pwsh)/ && !(low ~ /conhost(\.exe)?[[:space:]]+--headless/)) {
                printf "headless: %s:%d: schtasks runs powershell without conhost.exe --headless\n", file, start
                bad = 1
            } else if (file ~ /\.(bat|cmd)$/ && low ~ /^[[:space:]]*start[[:space:]]/ && low ~ /(powershell|pwsh|cmd|wt)(\.exe)?([[:space:]]|$)/ && low !~ /start[[:space:]]+\/b([[:space:]]|$)/ && low !~ /^[[:space:]]*start[[:space:]]+conhost(\.exe)?[[:space:]]+--headless([[:space:]]|$)/) {
                printf "headless: %s:%d: start opens a new console window (use start /b or conhost.exe --headless)\n", file, start
                bad = 1
            }
            buf = ""
        }
        {
            line = $0
            sub(/\r$/, "", line)
            if (buf == "") start = NR
            buf = buf line
            # PowerShell 백틱, Python 백슬래시 줄연속을 한 논리 줄로 합친다.
            if (line ~ /`[[:space:]]*$/ || line ~ /\\[[:space:]]*$/) { buf = buf " "; next }
            if (file ~ /\.py$/) {
                tmp = buf; opens = gsub(/\(/, "(", tmp); tmp = buf; closes = gsub(/\)/, ")", tmp)
                if (opens > closes) { buf = buf " "; next }
            }
            flush()
            prev = tolower(line)
        }
        END { flush(); exit bad }
    ' "$f" || fail=1
done
exit $fail
