#!/bin/sh
# 무엇을 막는가: 장비에서 콘솔 창을 띄우거나 포커스를 뺏는 실행 패턴.
# 왜 막는가: 사용자가 장비를 쓰는 중에 까만 콘솔 창이 깜빡이거나 포커스가
#   이동하면 작업이 방해받는다. 기능이 동작해도 실행 방식이 화면을 건드리면
#   비방해 실행 규칙(.silent/rules/device-and-setup.md §1 · TOOLS.md) 위반이다.
# 예외: 의도된 경우는 해당 줄이나 바로 윗줄에 `headless-ok: <이유>` 주석을
#   단다. 주석 줄과 문서(.md) 언급은 검사 대상이 아니다.
# 사용법: check-headless.sh <파일>...  (.ps1/.py/.bat/.cmd/.json)
#
# 막는 패턴:
#   1. CREATE_NEW_CONSOLE (Python 등에서 새 콘솔 할당)
#   2. -WindowStyle Hidden 단독 사용 (--headless나 wscript SW_HIDE 없이 쓰면
#      잠깐 창이 뜰 수 있음)
#   3. Start-Process로 powershell/pwsh/cmd를 직접 띄우는 경우와
#      conhost를 --headless 없이 띄우는 경우
#      (-Verb RunAs는 사용자가 직접 실행하는 관리자 승격이라 제외.
#       wt.exe는 숨김으로도 창이 생기므로 항상 막는다.)
#   4. 예약 작업 액션이 powershell.exe/pwsh/.bat/.cmd를 직접 가리키는 경우와
#      conhost를 --headless 없이 가리키는 경우
#      (인자가 변수면 같은 파일의 변수 대입에 --headless가 있는지 확인한다.)
#   5. schtasks /tr에 powershell/conhost/.bat/.cmd를 숨김 없이 넣는 경우
#   6. .bat/.cmd의 start로 powershell/cmd/wt를 새 창으로 여는 경우
#      (/b는 같은 콘솔이라 제외, start 바로 뒤가 conhost(.exe) --headless면
#       창 없이 분리 실행이라 제외)
#   7. .py에서 subprocess 등으로 powershell/pwsh/cmd/conhost를
#      CREATE_NO_WINDOW나 --headless 없이 띄우는 경우
#   8. 바로가기 TargetPath가 conhost인데 Arguments에 --headless가 없는 경우
#   9. .json 설정의 cmd가 conhost인데 args에 --headless가 없는 경우
#  10. 포커스 이동 API(SetFocus, SetForegroundWindow, BringWindowToTop,
#      AppActivate) 사용은 경고만 한다 (차단 아님). 의도된 경우는
#      headless-ok 주석으로 표시한다.

fail=0
for f in "$@"; do
    # 단계 1: 검사 대상 확장자만 고른다. 문서는 언급만으로 막지 않는다.
    case "$f" in
        *.ps1|*.py|*.bat|*.cmd|*.json) ;;
        *) continue ;;
    esac
    [ -f "$f" ] || continue
    # 단계 2: 파일을 두 번 읽는다. 첫 번째는 변수 대입 수집, 두 번째는 검사다.
    awk -v file="$f" '
        # 첫 번째 읽기: --headless가 들어간 변수 대입을 기억한다.
        # 예약 작업 인자가 변수일 때 그 변수가 숨김 실행인지 판단하는 근거다.
        FNR == NR {
            low = tolower($0)
            # wscript SW_HIDE 숨김 실행이 파일에 있으면 -WindowStyle Hidden은
            # 단독 사용이 아니므로 함께 기억한다.
            if (low ~ /wscript/) seen_wscript = 1
            if (low ~ /(sw_hide|shell.*run.*,[[:space:]]*0[[:space:]]*,)/) seen_hide = 1
            if (seen_wscript && seen_hide) file_wscript_hide = 1
            if (low ~ /--headless/ && match(low, /\$[a-z0-9_]+[[:space:]]*=/)) {
                name = substr(low, RSTART + 1, RLENGTH - 1)
                sub(/[[:space:]]*=$/, "", name)
                headless_var[name] = 1
            }
            next
        }
        function flush(   low, var) {
            if (buf == "") return
            low = tolower(buf)
            gsub(/"/, "", low)
            gsub(sprintf("%c", 39), "", low)
            # 주석 줄과 예외 표식은 검사하지 않는다.
            if (low ~ /^[[:space:]]*(#|::|rem[[:space:]])/) { buf = ""; return }
            if (low ~ /headless-ok:/ || prev ~ /headless-ok:/) { buf = ""; return }
            headless = (low ~ /--headless/)
            # 단계 3: .json 설정은 cmd/args 쌍만 본다.
            if (file ~ /\.json$/) {
                if (low ~ /cmd[[:space:]]*:[[:space:]]*conhost(\.exe)?([[:space:],]|$)/) {
                    # cmd와 args가 같은 줄에 있으면 그 자리에서 판단한다.
                    if (low ~ /args[[:space:]]*:/) {
                        if (!headless) {
                            printf "headless: %s:%d: json cmd runs conhost without --headless\n", file, start
                            bad = 1
                        }
                    } else {
                        pending = start
                    }
                } else if (pending && low ~ /args[[:space:]]*:/) {
                    if (!headless) {
                        printf "headless: %s:%d: json cmd runs conhost without --headless\n", file, pending
                        bad = 1
                    }
                    pending = 0
                }
                buf = ""; return
            }
            # 단계 4: 바로가기는 TargetPath 다음 Arguments 줄까지 봐야 판단된다.
            if (low ~ /targetpath[[:space:]]*=[[:space:]]*conhost(\.exe)?([[:space:]]|$)/) {
                pending = start
                buf = ""; return
            }
            if (pending && low ~ /\.arguments[[:space:]]*=/) {
                if (!headless) {
                    printf "headless: %s:%d: shortcut runs conhost without --headless\n", file, pending
                    bad = 1
                }
                pending = 0
                buf = ""; return
            }
            # 단계 5: 패턴별로 판정한다. 위에서부터 먼저 걸리는 것만 보고한다.
            # 포커스 이동 API는 경고만 하고 차단하지 않는다.
            if (low ~ /(setfocus|setforegroundwindow|bringwindowtotop|appactivate)[[:space:](]/) {
                printf "headless-warning: %s:%d: focus-moving API can steal focus (use a non-focus alternative or mark headless-ok)\n", file, start
            }
            if (low ~ /create_new_console/) {
                printf "headless: %s:%d: CREATE_NEW_CONSOLE allocates a console window\n", file, start
                bad = 1
            } else if (file ~ /\.py$/ && low ~ /(subprocess\.|popen|os\.system|os\.popen)/ && low ~ /((powershell|pwsh|conhost)(\.exe)?([[:space:],\]]|$)|cmd\.exe|cmd[[:space:]]+\/[ck]([[:space:]]|$))/ && low !~ /create_no_window/ && low !~ /0x08000000/ && !headless) {
                printf "headless: %s:%d: python subprocess console without CREATE_NO_WINDOW\n", file, start
                bad = 1
            } else if (low ~ /-windowstyle[[:space:]:]+hidden/ && !headless && !file_wscript_hide && low !~ /wscript/ && low !~ /sw_hide/ && low !~ /assert/) {
                printf "headless: %s:%d: -WindowStyle Hidden alone can still flash a window (use conhost.exe --headless or wscript SW_HIDE)\n", file, start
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
            } else if (low ~ /(new-scheduledtaskaction|register-autostarttask)/ && low ~ /-execute[[:space:]]+[^[:space:]]+/) {
                if (low ~ /-execute[[:space:]]+(powershell|pwsh)(\.exe)?/) {
                    printf "headless: %s:%d: scheduled task runs powershell directly (use conhost.exe --headless)\n", file, start
                    bad = 1
                } else if (low ~ /-execute[[:space:]]+[^[:space:]]*\.(bat|cmd)([[:space:]]|$)/) {
                    printf "headless: %s:%d: scheduled task runs a batch file directly (console window flashes)\n", file, start
                    bad = 1
                } else if (low ~ /-execute[[:space:]]+conhost(\.exe)?/) {
                    if (!headless) {
                        # 인자가 변수면 변수 대입에 --headless가 있었는지 본다.
                        var = ""
                        if (match(low, /-argument[[:space:]]+\$[a-z0-9_]+/)) {
                            var = substr(low, RSTART, RLENGTH)
                            sub(/-argument[[:space:]]+\$/, "", var)
                        }
                        if (var == "" || !(var in headless_var)) {
                            printf "headless: %s:%d: scheduled task runs conhost without --headless\n", file, start
                            bad = 1
                        }
                    }
                }
            } else if (low ~ /schtasks/ && low ~ /(powershell|pwsh|conhost|\.(bat|cmd))([[:space:]]|$)/ && !(low ~ /conhost(\.exe)?[[:space:]]+--headless/)) {
                printf "headless: %s:%d: schtasks runs a console without conhost.exe --headless\n", file, start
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
            if (buf == "") start = FNR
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
    ' "$f" "$f" || fail=1
done
exit $fail
