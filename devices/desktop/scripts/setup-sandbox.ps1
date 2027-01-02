# =====================================================================
# setup-sandbox : 샌드박스 안에 두 번째 Pickle을 띄울 준비를 한다
# =====================================================================
# 전체 흐름 (수도코드)
#
#   만약 (샌드박스 기능 켜짐 + 설정 파일 준비됨 + 자동 실행 예약됨):
#       건너뛴다 (SKIP)                      <- 다시 실행해도 안전
#   아니면:
#       1. Windows Sandbox 기능을 켠다        <- 관리자 권한 필요, 켠 뒤 재부팅 1회
#       2. tmp\sandbox 폴더에 파일을 만든다
#            - sandbox.wsb   : 샌드박스 설정 (더블클릭하면 샌드박스가 열림)
#            - install.ps1   : 샌드박스 안에서 Pickle·winget·Firefox·Muse를 설치·실행
#            - setup-winget.ps1     : 공용 winget 셋업 사본 (샌드박스 안에서 실행)
#            - setup-muse.ps1       : Muse 셋업 사본 (winget으로 Store 앱 설치)
#            - agent-aliases.json   : 창 제목 별칭 정본 사본 (config/agent-aliases.json)
#       3. pickle.com/download/windows에서 최신 Pickle 설치 파일(.msix)을 받는다
#       4. 로그인할 때 샌드박스가 자동으로 열리게 예약 작업을 등록한다
#
# 사용법: 로그인하면 샌드박스가 자동으로 열린다 (더블클릭 불필요)
#   -> Pickle 설치 -> winget 설치 -> Firefox 설치·기본 브라우저 지정
#   -> 지역을 호스트와 같게 -> Muse 설치·실행
#   -> Pickle 구글 로그인은 Firefox 프로필(tmp\sandbox\firefox-profile)이 호스트에
#      남아 재사용된다. 처음 한 번만 로그인하면 다음부터는 계정 선택만으로 된다.
#      프로필에는 구글 로그인 세션이 들어 있으니 자격증명으로 취급한다 (git 제외 tmp).
#   -> Muse 로그인은 매번 직접 (샌드박스 기본 지역 '세계'는 Store 소스가 거부함)
# 주의: 샌드박스는 닫으면 안쪽이 전부 지워진다. 열 때마다 설치를 다시 한다.
#       Firefox 프로필만 매핑 폴더에 남아 로그인 상태가 유지된다.
#       같은 Pickle 계정이면 일일 사용량 한도는 본체 Pickle과 공유한다.
#       최신 설치 파일 주소는 pickle.com/download/windows가 알려 준다
#       (홈페이지 HTML에는 .msix 링크가 직접 들어 있지 않다).
# 텔레메트리·데이터: Windows Sandbox에는 여기서 끌 별도 설정이 없고,
#       Pickle 계정·데이터 설정은 앱 안에서 한다.
# =====================================================================

# =====================================================================
# 1단계: 로그 출력 준비
#   셋업 전체 실행이면 공용 로그를 쓰고, 혼자 실행해도 동작하게 한다
# =====================================================================
$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($repoRoot) { Join-Path $repoRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
. (Join-Path $repoRoot 'tools\shared\lib-autostart.ps1')

# =====================================================================
# 2단계: 파일이 놓일 자리 정하기
#   저장소 루트 아래 tmp\sandbox 폴더를 쓴다 (git에는 안 올라감)
# =====================================================================
$sandboxDir = Join-Path $repoRoot 'tmp\sandbox'
$wsbPath = Join-Path $sandboxDir 'sandbox.wsb'
$launcherPath = Join-Path $sandboxDir 'open-sandbox.ps1'
$windowConfigPath = Join-Path $sandboxDir 'window.json'
# Launcher is base64 so its here-strings cannot break this script's parsing.
$launcherScript = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('IyBPcGVucyBXaW5kb3dzIFNhbmRib3ggYW5kIHBsYWNlcyBpdHMgd2luZG93IHBlciB3aW5kb3cuanNvbi4KIyBDb25maWc6IG1vbml0b3IgKCJwcmltYXJ5IiwgaW5kZXgsIG9yIGRldmljZSBuYW1lKSwgcG9zaXRpb24KIyAoImNlbnRlciIsICJsZWZ0IiwgInJpZ2h0IiwgInRvcCIsICJib3R0b20iLCBvciB4L3kgcGl4ZWxzKSwKIyB3aWR0aFJhdGlvL2hlaWdodFJhdGlvICgwLTEpIG9mIHRoZSBtb25pdG9yIHdvcmsgYXJlYSAob3Igd2lkdGgvaGVpZ2h0KS4KJEVycm9yQWN0aW9uUHJlZmVyZW5jZSA9ICdTaWxlbnRseUNvbnRpbnVlJwokZGlyID0gJFBTU2NyaXB0Um9vdAokY29uZmlnUGF0aCA9IEpvaW4tUGF0aCAkZGlyICd3aW5kb3cuanNvbicKJGNvbmZpZyA9IGlmIChUZXN0LVBhdGggJGNvbmZpZ1BhdGgpIHsgR2V0LUNvbnRlbnQgJGNvbmZpZ1BhdGggLVJhdyB8IENvbnZlcnRGcm9tLUpzb24gfQpTdGFydC1Qcm9jZXNzICdDOlxXaW5kb3dzXFN5c3RlbTMyXFdpbmRvd3NTYW5kYm94LmV4ZScgLUFyZ3VtZW50TGlzdCAoSm9pbi1QYXRoICRkaXIgJ3NhbmRib3gud3NiJykKaWYgKC1ub3QgJGNvbmZpZykgeyByZXR1cm4gfQpBZGQtVHlwZSAtQXNzZW1ibHlOYW1lIFN5c3RlbS5XaW5kb3dzLkZvcm1zCkFkZC1UeXBlIEAnCnVzaW5nIFN5c3RlbTsKdXNpbmcgU3lzdGVtLlJ1bnRpbWUuSW50ZXJvcFNlcnZpY2VzOwpwdWJsaWMgY2xhc3MgU2FuZGJveFdpbmRvdyB7CiAgICBwdWJsaWMgZGVsZWdhdGUgYm9vbCBFbnVtUHJvYyhJbnRQdHIgaCwgSW50UHRyIGwpOwogICAgW0RsbEltcG9ydCgidXNlcjMyLmRsbCIpXSBwdWJsaWMgc3RhdGljIGV4dGVybiBib29sIEVudW1XaW5kb3dzKEVudW1Qcm9jIGNiLCBJbnRQdHIgbCk7CiAgICBbRGxsSW1wb3J0KCJ1c2VyMzIuZGxsIildIHB1YmxpYyBzdGF0aWMgZXh0ZXJuIGJvb2wgSXNXaW5kb3dWaXNpYmxlKEludFB0ciBoKTsKICAgIFtEbGxJbXBvcnQoInVzZXIzMi5kbGwiKV0gcHVibGljIHN0YXRpYyBleHRlcm4gdWludCBHZXRXaW5kb3dUaHJlYWRQcm9jZXNzSWQoSW50UHRyIGgsIG91dCB1aW50IHBpZCk7CiAgICBbRGxsSW1wb3J0KCJ1c2VyMzIuZGxsIildIHB1YmxpYyBzdGF0aWMgZXh0ZXJuIGJvb2wgTW92ZVdpbmRvdyhJbnRQdHIgaCwgaW50IHgsIGludCB5LCBpbnQgdywgaW50IGh0LCBib29sIHJlcGFpbnQpOwogICAgW0RsbEltcG9ydCgidXNlcjMyLmRsbCIpXSBwdWJsaWMgc3RhdGljIGV4dGVybiBJbnRQdHIgU2V0VGhyZWFkRHBpQXdhcmVuZXNzQ29udGV4dChJbnRQdHIgY3R4KTsKfQonQApbdm9pZF1bU2FuZGJveFdpbmRvd106OlNldFRocmVhZERwaUF3YXJlbmVzc0NvbnRleHQoW0ludFB0cl0oLTQpKQokdGFyZ2V0ID0gW0ludFB0cl06Olplcm8KZm9yICgkaSA9IDA7ICRpIC1sdCA2MCAtYW5kICR0YXJnZXQgLWVxIFtJbnRQdHJdOjpaZXJvOyAkaSsrKSB7CiAgICBbU2FuZGJveFdpbmRvd106OkVudW1XaW5kb3dzKHsKICAgICAgICBwYXJhbSgkaCwgJGwpCiAgICAgICAgaWYgKFtTYW5kYm94V2luZG93XTo6SXNXaW5kb3dWaXNpYmxlKCRoKSkgewogICAgICAgICAgICAkcGlkT3V0ID0gMAogICAgICAgICAgICBbdm9pZF1bU2FuZGJveFdpbmRvd106OkdldFdpbmRvd1RocmVhZFByb2Nlc3NJZCgkaCwgW3JlZl0kcGlkT3V0KQogICAgICAgICAgICAkcHJvYyA9IEdldC1Qcm9jZXNzIC1JZCAkcGlkT3V0IC1FcnJvckFjdGlvbiBTaWxlbnRseUNvbnRpbnVlCiAgICAgICAgICAgIGlmICgkcHJvYyAtYW5kICRwcm9jLlByb2Nlc3NOYW1lIC1lcSAnV2luZG93c1NhbmRib3hSZW1vdGVTZXNzaW9uJykgeyAkc2NyaXB0OnRhcmdldCA9ICRoIH0KICAgICAgICB9CiAgICAgICAgcmV0dXJuICR0cnVlCiAgICB9LCBbSW50UHRyXTo6WmVybykgfCBPdXQtTnVsbAogICAgaWYgKCR0YXJnZXQgLWVxIFtJbnRQdHJdOjpaZXJvKSB7IFN0YXJ0LVNsZWVwIC1TZWNvbmRzIDIgfQp9CmlmICgkdGFyZ2V0IC1lcSBbSW50UHRyXTo6WmVybykgeyByZXR1cm4gfQokc2NyZWVucyA9IFtTeXN0ZW0uV2luZG93cy5Gb3Jtcy5TY3JlZW5dOjpBbGxTY3JlZW5zCiRzY3JlZW4gPSBpZiAoJGNvbmZpZy5tb25pdG9yIC1lcSAncHJpbWFyeScgLW9yICRudWxsIC1lcSAkY29uZmlnLm1vbml0b3IpIHsKICAgICRzY3JlZW5zIHwgV2hlcmUtT2JqZWN0IHsgJF8uUHJpbWFyeSB9IHwgU2VsZWN0LU9iamVjdCAtRmlyc3QgMQp9IGVsc2VpZiAoJGNvbmZpZy5tb25pdG9yIC1pcyBbaW50XSAtb3IgIiQoJGNvbmZpZy5tb25pdG9yKSIgLW1hdGNoICdeXGQrJCcpIHsKICAgICRzY3JlZW5zW1tpbnRdJGNvbmZpZy5tb25pdG9yXQp9IGVsc2UgewogICAgJHNjcmVlbnMgfCBXaGVyZS1PYmplY3QgeyAkXy5EZXZpY2VOYW1lIC1lcSAkY29uZmlnLm1vbml0b3IgfSB8IFNlbGVjdC1PYmplY3QgLUZpcnN0IDEKfQppZiAoLW5vdCAkc2NyZWVuKSB7ICRzY3JlZW4gPSAkc2NyZWVuc1swXSB9CiR3b3JrID0gJHNjcmVlbi5Xb3JraW5nQXJlYQokd2lkdGggPSBpZiAoJGNvbmZpZy53aWR0aCkgeyBbaW50XSRjb25maWcud2lkdGggfSBlbHNlIHsgW2ludF0oJHdvcmsuV2lkdGggKiAkY29uZmlnLndpZHRoUmF0aW8pIH0KJGhlaWdodCA9IGlmICgkY29uZmlnLmhlaWdodCkgeyBbaW50XSRjb25maWcuaGVpZ2h0IH0gZWxzZSB7IFtpbnRdKCR3b3JrLkhlaWdodCAqICRjb25maWcuaGVpZ2h0UmF0aW8pIH0KJHggPSBzd2l0Y2ggKCIkKCRjb25maWcucG9zaXRpb24pIikgewogICAgJ2xlZnQnIHsgJHdvcmsuTGVmdCB9CiAgICAncmlnaHQnIHsgJHdvcmsuUmlnaHQgLSAkd2lkdGggfQogICAgZGVmYXVsdCB7ICR3b3JrLkxlZnQgKyBbaW50XSgoJHdvcmsuV2lkdGggLSAkd2lkdGgpIC8gMikgfQp9CiR5ID0gc3dpdGNoICgiJCgkY29uZmlnLnBvc2l0aW9uKSIpIHsKICAgICd0b3AnIHsgJHdvcmsuVG9wIH0KICAgICdib3R0b20nIHsgJHdvcmsuQm90dG9tIC0gJGhlaWdodCB9CiAgICBkZWZhdWx0IHsgJHdvcmsuVG9wICsgW2ludF0oKCR3b3JrLkhlaWdodCAtICRoZWlnaHQpIC8gMikgfQp9CmlmICgkbnVsbCAtbmUgJGNvbmZpZy54KSB7ICR4ID0gW2ludF0kY29uZmlnLnggfQppZiAoJG51bGwgLW5lICRjb25maWcueSkgeyAkeSA9IFtpbnRdJGNvbmZpZy55IH0KIyBUaGUgc2FuZGJveCB3aW5kb3cgcmVzaXplcyBpdHNlbGYgd2hpbGUgdGhlIGd1ZXN0IGJvb3RzLCBvdmVycmlkaW5nIGEKIyBzaW5nbGUgTW92ZVdpbmRvdy4gUmUtYXBwbHkgdGhlIHBsYWNlbWVudCBmb3IgNDAgc2Vjb25kcy4KZm9yICgkaSA9IDA7ICRpIC1sdCAyMDsgJGkrKykgewogICAgW3ZvaWRdW1NhbmRib3hXaW5kb3ddOjpNb3ZlV2luZG93KCR0YXJnZXQsICR4LCAkeSwgJHdpZHRoLCAkaGVpZ2h0LCAkdHJ1ZSkKICAgIFN0YXJ0LVNsZWVwIC1TZWNvbmRzIDIKfQoK'))
$installPath = Join-Path $sandboxDir 'install.ps1'
$wingetSrc = Join-Path $repoRoot 'devices\generic-windows\scripts\setup-winget.ps1'
$museSrc = Join-Path $PSScriptRoot 'setup-muse.ps1'
$aliasSrc = Join-Path $repoRoot 'config\agent-aliases.json'
$wingetDest = Join-Path $sandboxDir 'setup-winget.ps1'
$museDest = Join-Path $sandboxDir 'setup-muse.ps1'
$aliasDest = Join-Path $sandboxDir 'agent-aliases.json'
$logSrc = Join-Path $repoRoot 'tools\silent-log\silent-log.ps1'
$logDest = Join-Path $sandboxDir 'silent-log.ps1'

# =====================================================================
# 3단계: 샌드박스 안에서 돌 설치 스크립트 내용
#   샌드박스가 열리면 이 스크립트가 자동으로 실행된다
#   공유 폴더의 .msix를 설치하고 -> Pickle을 실행하고 -> 창을 열어 둔 채 로그를 남긴다
# =====================================================================
$installScript = @'
# Runs inside Windows Sandbox at logon: install Pickle from the .msix in the
# mapped host folder, then winget (setup-winget.ps1), then Muse from the
# Microsoft Store (setup-muse.ps1). Each step logs start/result to
# install-steps.log so the failing step is identifiable from the host.
$ErrorActionPreference = 'Stop'
$sandboxHome = 'C:\Users\WDAGUtilityAccount\sandbox'
$stepLog = "$sandboxHome\install-steps.log"
. "$sandboxHome\silent-log.ps1"
# Progress checklist shown in this console window so the current step is
# visible inside the sandbox without reading install-steps.log on the host.
$script:bootStart = Get-Date
$script:stepState = [ordered]@{
    PICKLE  = 'waiting'
    WINGET  = 'waiting'
    FIREFOX = 'waiting'
    MUSE    = 'waiting'
    LAUNCH  = 'waiting'
}
$script:stepLabel = @{
    PICKLE  = 'Pickle install'
    WINGET  = 'winget install'
    FIREFOX = 'Firefox install + profile'
    MUSE    = 'Muse install'
    LAUNCH  = 'Launch Pickle'
}
function Show-Progress([string]$Current) {
    $elapsed = [int]((Get-Date) - $script:bootStart).TotalSeconds
    try { $Host.UI.RawUI.WindowTitle = "Sandbox setup: $Current (${elapsed}s)" } catch { <# silent-log-exception: best effort cleanup #> }
    # Progress console stays on top as a small strip so install state is
    # always visible; it minimizes itself when DONE.
    try {
        $console = [SandboxProgress.Win32]::GetConsoleWindow()
        if ($Current -eq 'done') {
            [void][SandboxProgress.Win32]::SetWindowPos($console, [IntPtr](-2), 0, 0, 0, 0, 0x0043)
            [void][SandboxProgress.Win32]::ShowWindow($console, 6)
        } else {
            [void][SandboxProgress.Win32]::SetWindowPos($console, [IntPtr](-1), 0, 0, 0, 0, 0x0043)
        }
    } catch { <# silent-log-exception: best effort cleanup #> }
    Write-Host ''
    Write-Host "=== Sandbox setup (${elapsed}s elapsed) ===" -ForegroundColor Cyan
    foreach ($key in $script:stepState.Keys) {
        $mark = switch ($script:stepState[$key]) {
            'done'    { '[x]' }
            'running' { '[>]' }
            'failed'  { '[!]' }
            'skipped' { '[-]' }
            default   { '[ ]' }
        }
        $color = switch ($script:stepState[$key]) {
            'done'    { 'Green' }
            'running' { 'Yellow' }
            'failed'  { 'Red' }
            default   { 'Gray' }
        }
        Write-Host ("  {0} {1} ({2})" -f $mark, $script:stepLabel[$key], $script:stepState[$key]) -ForegroundColor $color
    }
    Write-Host ''
}
function Write-Step([string]$Msg) {
    $level = if ($Msg -match ' FAILED') { 'error' } elseif ($Msg -match ' SKIPPED') { 'warn' } else { 'info' }
    Write-LogConsole 'sandbox-install' $Msg
    try { Write-LogfmtFile $stepLog $level $Msg @{} } catch { <# silent-log-exception: best effort cleanup #> }
    foreach ($key in @($script:stepState.Keys)) {
        if ($Msg -like "$key *") {
            $script:stepState[$key] = if ($Msg -match ' OK( |$)') { 'done' }
                elseif ($Msg -match ' FAILED') { 'failed' }
                elseif ($Msg -match ' SKIPPED') { 'skipped' }
                else { 'running' }
            Show-Progress $script:stepLabel[$key]
            break
        }
    }
    if ($Msg -eq 'DONE') {
        $script:stepState['LAUNCH'] = 'done'
        Show-Progress 'done'
    }
}
# Agent window names come from the shared registry (config/agent-aliases.json,
# copied here as agent-aliases.json). No window-title literals live in this script.
$script:agentAliases = @{}
$script:agentProcesses = @{}
try {
    $aliasData = Get-Content -LiteralPath "$sandboxHome\agent-aliases.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($entry in $aliasData.agents.PSObject.Properties) {
        $script:agentAliases[$entry.Name] = @($entry.Value.aliases | ForEach-Object { [string]$_ })
        if ($entry.Value.process) { $script:agentProcesses[$entry.Name] = [string]$entry.Value.process }
    }
} catch {
    Write-Step "ALIASES load failed: $($_.Exception.Message)"
}
# Find an app window: process name first, then a window-title alias (either language).
function Get-AgentWindow([string[]]$Agents) {
    $names = @()
    $terms = @()
    foreach ($agent in $Agents) {
        if ($script:agentProcesses.ContainsKey($agent)) { $names += $script:agentProcesses[$agent] }
        if ($script:agentAliases.ContainsKey($agent)) { $terms += $script:agentAliases[$agent] }
    }
    $candidates = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
        $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle -and ($_.MainWindowTitle -notlike 'Sandbox setup*')
    })
    foreach ($name in $names) {
        $hit = $candidates | Where-Object { $_.ProcessName -eq $name } | Select-Object -First 1
        if ($hit) { return $hit }
    }
    foreach ($proc in $candidates) {
        $title = $proc.MainWindowTitle
        foreach ($term in $terms) {
            if ($term -and $title -like "*$term*") { return $proc }
        }
    }
    return $null
}
function Get-VisibleWindowInfo {
    $items = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle } | ForEach-Object { "$($_.ProcessName): $($_.MainWindowTitle)" })
    return (@($items | Select-Object -First 30) -join ' | ')
}
# Make this console easy to spot: bigger window, brought to the front.
try { $Host.UI.RawUI.WindowSize = New-Object Management.Automation.Host.Size(64, 14) } catch { <# silent-log-exception: best effort cleanup #> }
try {
    $memberDef = '[DllImport("kernel32.dll")] public static extern IntPtr GetConsoleWindow(); ' +
        '[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow); ' +
        '[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd); ' +
        '[DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int X, int Y, int cx, int cy, uint uFlags);'
    Add-Type -Namespace SandboxProgress -Name Win32 -MemberDefinition $memberDef
    $console = [SandboxProgress.Win32]::GetConsoleWindow()
    Write-Step "CONSOLE handle=$console"
    [void][SandboxProgress.Win32]::ShowWindow($console, 5)
    [void][SandboxProgress.Win32]::SetWindowPos($console, [IntPtr](-1), 0, 0, 900, 400, 0x0040)
    [void][SandboxProgress.Win32]::SetForegroundWindow($console)
} catch { <# silent-log-exception: best effort cleanup #> }
# LogonCommand runs hidden, so show progress in a second console window.
try {
    $tailPath = "$env:TEMP\sandbox-progress.ps1"
    [IO.File]::WriteAllText($tailPath, [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('CiRIb3N0LlVJLlJhd1VJLldpbmRvd1RpdGxlID0gJ1NhbmRib3ggc2V0dXAgcHJvZ3Jlc3MnCiRsb2dQYXRoID0gJ0M6XFVzZXJzXFdEQUdVdGlsaXR5QWNjb3VudFxzYW5kYm94XGluc3RhbGwtc3RlcHMubG9nJwokYm9vdFN0YXJ0ID0gR2V0LURhdGUKJHNlZW4gPSAwCldyaXRlLUhvc3QgJ1NhbmRib3ggc2V0dXAgcHJvZ3Jlc3MnCmZvciAoJGkgPSAwOyAkaSAtbHQgMTUwOyAkaSsrKSB7CiAgICBpZiAoVGVzdC1QYXRoICRsb2dQYXRoKSB7CiAgICAgICAgJGxpbmVzID0gQChHZXQtQ29udGVudCAkbG9nUGF0aCAtRXJyb3JBY3Rpb24gU2lsZW50bHlDb250aW51ZSkKICAgICAgICBpZiAoJGxpbmVzLkNvdW50IC1ndCAkc2VlbikgewogICAgICAgICAgICAkbGluZXNbJHNlZW4uLigkbGluZXMuQ291bnQgLSAxKV0gfCBGb3JFYWNoLU9iamVjdCB7IFdyaXRlLUhvc3QgJF8gfQogICAgICAgICAgICAkc2VlbiA9ICRsaW5lcy5Db3VudAogICAgICAgICAgICBpZiAoJGxpbmVzWy0xXSAtbWF0Y2ggJ0RPTkUkJykgeyBicmVhayB9CiAgICAgICAgfQogICAgfQogICAgU3RhcnQtU2xlZXAgLVNlY29uZHMgMgp9ClN0YXJ0LVNsZWVwIC1TZWNvbmRzIDUK')))
    # headless-ok: progress console inside the sandbox guest, not the host desktop
    Start-Process powershell.exe -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $tailPath
    Write-Step 'PROGRESS console started'
} catch { Write-Step "PROGRESS console failed: $($_.Exception.Message)" }
Show-Progress 'starting'
# The sandbox image cannot load Microsoft.PowerShell.Archive, so
# setup-winget.ps1's Expand-Archive fails there. Shim it with .NET zip.
function Expand-Archive {
    param(
        [Parameter(Position = 0)][string]$Path,
        [Parameter(Position = 1)][string]$DestinationPath,
        [switch]$Force
    )
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    if (Test-Path -LiteralPath $DestinationPath) {
        Remove-Item -LiteralPath $DestinationPath -Recurse -Force
    }
    [System.IO.Compression.ZipFile]::ExtractToDirectory($Path, $DestinationPath)
}
try { Start-Transcript -Path "$sandboxHome\install.log" -Force | Out-Null } catch { <# silent-log-exception: best effort cleanup #> }
# Reset the step log at the start of each run so old entries do not pile up.
try {
    $stepLogDir = Split-Path -Parent $stepLog
    if ($stepLogDir -and -not (Test-Path -LiteralPath $stepLogDir)) { New-Item -ItemType Directory -Force -Path $stepLogDir | Out-Null }
    Set-Content -LiteralPath $stepLog -Value '' -Encoding utf8
} catch { <# silent-log-exception: best effort cleanup #> }
try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $isAdmin = ([Security.Principal.WindowsPrincipal]$identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    Write-Step "START user=$($identity.Name) isAdmin=$isAdmin"
    # Dark system theme, visual effects off (remote-drawn screen is slow).
    try {
        $personalize = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize'
        New-Item -Path $personalize -Force | Out-Null
        Set-ItemProperty -Path $personalize -Name AppsUseLightTheme -Value 0 -Type DWord
        Set-ItemProperty -Path $personalize -Name SystemUsesLightTheme -Value 0 -Type DWord
        Write-Step 'THEME dark applied'
    } catch { Write-Step "THEME failed: $($_.Exception.Message)" }
    # VisualEffects may be missing on a fresh profile; create the key so a
    # missing key does not report the dark theme above as failed.
    try {
        $visualEffects = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects'
        New-Item -Path $visualEffects -Force | Out-Null
        Set-ItemProperty -Path $visualEffects -Name VisualFXSetting -Value 2 -Type DWord
        Write-Step 'THEME visual effects off'
    } catch { Write-Step "THEME visual effects failed: $($_.Exception.Message)" }

    # Step 1: Pickle
    try {
        $msixFile = Get-ChildItem "$sandboxHome\*.msix" -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if (-not $msixFile) { throw 'No .msix file in C:\Users\WDAGUtilityAccount\sandbox' }
        Write-Step "PICKLE installing $($msixFile.Name)"
        Add-AppxPackage -Path $msixFile.FullName -ErrorAction Stop
        $package = Get-AppxPackage -Name 'Pickle.Desktop' -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $package) { throw 'Pickle package Pickle.Desktop not found after install' }
        Write-Step "PICKLE OK $($package.PackageFullName)"
        # Restore the Pickle app state backed up on the host (session
        # cookies/tokens) so login survives sandbox close, like the Firefox
        # profile. Treat tmp\sandbox\pickle-state as a credential.
        $script:pickleStateDir = "$env:LOCALAPPDATA\Packages\$($package.PackageFamilyName)"
        $script:pickleBackupDir = "$sandboxHome\pickle-state"
        # No state restore: full restore stuck Pickle on its splash screen
        # (2026-12-31) and selective account restore still was not logged
        # in (2027-01-01). The session is bound to the machine/user, so
        # copied files cannot log in. Clean start every boot; login via
        # the Firefox Google session or QR.
        Write-Step 'PICKLE clean start (state restore does not log in)'
    } catch {
        Write-Step "PICKLE FAILED: $($_.Exception.Message)"
    }

    # Step 2: winget (App Installer) via the shared setup-winget.ps1
    $wingetOk = $false
    try {
        Write-Step 'WINGET installing via setup-winget.ps1'
        & "$sandboxHome\setup-winget.ps1"
        $alias = "$env:LOCALAPPDATA\Microsoft\WindowsApps\winget.exe"
        if (Test-Path $alias) {
            $version = & $alias --version
            Write-Step "WINGET OK version=$version alias=$alias"
            $wingetOk = $true
        } else {
            throw "winget alias not found after setup: $alias"
        }
    } catch {
        Write-Step "WINGET FAILED: $($_.Exception.Message)"
        Write-Step "WINGET stack: $($_.ScriptStackTrace)"
    }


    # Step 3: Firefox with a persistent profile in the mapped host folder.
    # Pickle Google sign-in opens the default browser; pointing it at Firefox
    # with a profile that survives sandbox close keeps the Google session, so
    # only the first sign-in is manual. The profile holds session cookies:
    # treat tmp\sandbox\firefox-profile as a credential.
    if ($wingetOk) {
        try {
            $windowsApps = "$env:LOCALAPPDATA\Microsoft\WindowsApps"
            if ($env:PATH -notlike "*$windowsApps*") { $env:PATH = "$windowsApps;$env:PATH" }
            Write-Step 'FIREFOX installing via winget'
            $wingetOut = & winget.exe install --id Mozilla.Firefox -e --source winget --silent --accept-source-agreements --accept-package-agreements 2>&1
            Write-Step "FIREFOX winget exit=$LASTEXITCODE $($wingetOut | Select-Object -Last 1)"
            $firefoxExe = Join-Path $env:ProgramFiles 'Mozilla Firefox\firefox.exe'
            if (-not (Test-Path $firefoxExe)) {
                # winget can fail silently in the sandbox; fall back to the
                # official Mozilla installer, cached in the mapped folder.
                $installer = "$sandboxHome\firefox-setup.exe"
                if (-not (Test-Path $installer)) {
                    Write-Step 'FIREFOX downloading installer from mozilla.org'
                    & curl.exe -fL -o $installer 'https://download.mozilla.org/?product=firefox-latest-ssl&os=win64&lang=ko'
                    if ($LASTEXITCODE -ne 0) { throw "Firefox installer download failed: exit code $LASTEXITCODE" }
                }
                Write-Step 'FIREFOX installing from cached installer'
                Start-Process $installer -ArgumentList '/S' -Wait
            }
            if (-not (Test-Path $firefoxExe)) { throw "firefox.exe not found after install: $firefoxExe" }
            $profileDir = "$sandboxHome\firefox-profile"
            # SQLite WAL on the mapped folder fails with disk I/O errors and
            # Firefox rebuilds cookies.sqlite empty on the next boot. Run the
            # profile from local disk and sync it back to the mapped folder.
            $localProfile = "$env:USERPROFILE\firefox-profile"
            New-Item -ItemType Directory -Force $profileDir | Out-Null
            $userJs = Join-Path $profileDir 'user.js'
            if (-not (Test-Path $userJs)) {
                @(
                    'user_pref("toolkit.telemetry.enabled", false);',
                    'user_pref("datareporting.healthreport.uploadEnabled", false);',
                    'user_pref("datareporting.policy.dataSubmissionEnabled", false);',
                    'user_pref("app.shield.optoutstudies.enabled", false);',
                    'user_pref("browser.shell.checkDefaultBrowser", false);',
                    'user_pref("browser.startup.homepage_override.mstone", "ignore");',
                    'user_pref("privacy.sanitize.sanitizeOnShutdown", false);',
                    'user_pref("privacy.clearOnShutdown.cookies", false);',
                    'user_pref("network.cookie.lifetimePolicy", 0);',
                    'user_pref("browser.privatebrowsing.autostart", false);'
                ) | Set-Content -LiteralPath $userJs -Encoding ascii
            }
            # Register the persistent profile as the default profile so plain
            # firefox.exe launches (protocol handler) reuse it.
            $profilesIniDir = "$env:APPDATA\Mozilla\Firefox"
            New-Item -ItemType Directory -Force $profilesIniDir | Out-Null
            @(
                '[Profile0]',
                'Name=sandbox-persistent',
                'IsRelative=0',
                "Path=$localProfile",
                'Default=1',
                '',
                '[General]',
                'StartWithLastProfile=1',
                'Version=2'
            ) | Set-Content -LiteralPath (Join-Path $profilesIniDir 'profiles.ini') -Encoding ascii
            # Route http/https to Firefox. Changing the default browser is
            # blocked in the sandbox: firefox -setDefaultBrowser does not
            # take effect and UCPD denies UserChoiceLatest writes for
            # http/https. Instead override the MSEdgeHTM open command under
            # HKCU Classes, which wins over HKLM when Windows resolves the
            # (still Edge) default ProgId. Sandbox-only, profile persists.
            $edgeCmdKey = 'HKCU:\SOFTWARE\Classes\MSEdgeHTM\shell\open\command'
            New-Item -Path $edgeCmdKey -Force | Out-Null
            $firefoxCmd = "`"$firefoxExe`" -profile `"$localProfile`" -osint -url `"%1`""
            # Copy the persistent profile to local disk (skip caches), then
            # sync session files back to the mapped folder every 15 seconds
            # so closing the sandbox keeps the Google session.
            New-Item -ItemType Directory -Force $localProfile | Out-Null
            & robocopy.exe $profileDir $localProfile /E /XD cache2 startupCache crashes minidumps datareporting safebrowsing gmp-gmpopenh264 gmp-widevinecdm /XF .parentlock /NFL /NDL /NJH /NJS | Out-Null
            $watcherPath = "$env:TEMP\firefox-profile-sync.ps1"
            @(
                "while (`$true) {",
                "    Start-Sleep -Seconds 15",
                "    foreach (`$f in 'cookies.sqlite','cookies.sqlite-wal','cookies.sqlite-shm','logins.json','key4.db','prefs.js','sessionstore.jsonlz4','places.sqlite','webappsstore.sqlite','storage.sqlite','permissions.sqlite') {",
                "        `$src = Join-Path '$localProfile' `$f",
                "        if (Test-Path `$src) { Copy-Item `$src (Join-Path '$profileDir' `$f) -Force -ErrorAction SilentlyContinue }",
                "    }",
                "}"
            ) | Set-Content -LiteralPath $watcherPath -Encoding ascii
            Start-Process conhost.exe -ArgumentList '--headless', 'powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $watcherPath
            Write-Step 'FIREFOX profile copied to local disk, sync watcher started'
            Write-Step "FIREFOX MSEdgeHTM command overridden: $firefoxCmd"
            Start-Sleep -Seconds 3
            $choice = (Get-ItemProperty 'HKCU:\SOFTWARE\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoiceLatest\ProgId' -ErrorAction SilentlyContinue).ProgId
            if (-not $choice) { $choice = (Get-ItemProperty 'HKCU:\SOFTWARE\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice' -ErrorAction SilentlyContinue).ProgId }
            Write-Step "FIREFOX OK profile=$profileDir httpsProgId=$choice"
        } catch {
            Write-Step "FIREFOX FAILED: $($_.Exception.Message)"
            Write-Step "FIREFOX stack: $($_.ScriptStackTrace)"
        }
    } else {
        Write-Step 'FIREFOX SKIPPED: winget step failed'
    }

    # Launch Pickle before Muse: the Store install below can take minutes
    # (observed 2026-12-31), and Pickle is the point of this sandbox.
    try {
        Start-Process 'shell:AppsFolder\Pickle.Desktop_kjx22g8qze1fg!Main'
        # The Start menu can be open over Pickle after boot; close it and
        # bring the Pickle window to the front.
        Start-Sleep -Seconds 4
        try {
            $shell = New-Object -ComObject WScript.Shell
            $shell.SendKeys('{ESC}')
            Start-Sleep -Milliseconds 500
            # Maximize repeatedly: the first window can be the splash, and
            # the real main window opens later at normal size.
            for ($try = 0; $try -lt 6; $try++) {
                $shell.SendKeys('{ESC}')
                $pickleWindow = Get-AgentWindow @('pickle')
                if ($pickleWindow) {
                    [void][SandboxProgress.Win32]::ShowWindow($pickleWindow.MainWindowHandle, 3)  # SW_MAXIMIZE
                    [void][SandboxProgress.Win32]::SetForegroundWindow($pickleWindow.MainWindowHandle)
                    Write-Step "LAUNCH Pickle window maximized (title=$($pickleWindow.MainWindowTitle))"
                } else {
                    Write-Step 'LAUNCH Pickle window not found yet'
                }
                Start-Sleep -Seconds 5
            }
            if (-not $pickleWindow) {
                Write-Step "INFO windows: $(Get-VisibleWindowInfo)"
            }
        } catch { <# silent-log-exception: best effort cleanup #> }
        # Back up the Pickle app state to the mapped host folder every
        # 15 seconds so the login session survives sandbox close.
        if ($script:pickleStateDir -and $script:pickleBackupDir) {
            $watcherPath = "$env:TEMP\pickle-state-sync.ps1"
            @(
                "while (`$true) {",
                "    Start-Sleep -Seconds 15",
                "    & robocopy.exe '$script:pickleStateDir' '$script:pickleBackupDir' /E /XD AC TempState /R:1 /W:1 /NFL /NDL /NJH /NJS | Out-Null",
                "    & cmdkey.exe /list 2>&1 | Set-Content -LiteralPath '$sandboxHome\pickle-vault.txt' -Encoding utf8",
                "    try { [void][Windows.Security.Credentials.PasswordVault,Windows.Security.Credentials,ContentType=WindowsRuntime]; ([Windows.Security.Credentials.PasswordVault]::new()).RetrieveAll() | ForEach-Object { `$_.Resource + ' | ' + `$_.UserName }; 'END' | Set-Content -LiteralPath '$sandboxHome\pickle-passwordvault.txt' -Encoding utf8 } catch { `$_.Exception.Message | Set-Content -LiteralPath '$sandboxHome\pickle-passwordvault.txt' -Encoding utf8 }",
                "}"
            ) | Set-Content -LiteralPath $watcherPath -Encoding ascii
            Start-Process conhost.exe -ArgumentList '--headless', 'powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $watcherPath
            Write-Step 'LAUNCH Pickle state backup watcher started'
        }
        Write-Step 'LAUNCH OK Pickle launched'
    } catch {
        Write-Step "LAUNCH FAILED: $($_.Exception.Message)"
    }

    # Step 4: Muse via the shared setup-muse.ps1 (needs winget on PATH)
    if ($wingetOk) {
        try {
            $windowsApps = "$env:LOCALAPPDATA\Microsoft\WindowsApps"
            if ($env:PATH -notlike "*$windowsApps*") { $env:PATH = "$windowsApps;$env:PATH" }
            # The sandbox region defaults to "World" (GeoId 39070), which the
            # msstore source rejects (0x8a15003b Rest API internal error).
            # Set the host region (baked in by setup-sandbox.ps1).
            try {
                Set-WinHomeLocation -GeoId __GEOID__
                Write-Step 'MUSE region set to GeoId __GEOID__ (host region)'
            } catch { Write-Step "MUSE region set failed: $($_.Exception.Message)" }
            Write-Step 'MUSE installing via setup-muse.ps1'
            & "$sandboxHome\setup-muse.ps1"
            $muse = Get-AppxPackage -Name 'Facebook.Muse' -ErrorAction SilentlyContinue | Select-Object -First 1
            if (-not $muse) { throw 'Muse package Facebook.Muse not found after install' }
            Write-Step "MUSE OK $($muse.PackageFullName)"
            Start-Process 'shell:AppsFolder\Facebook.Muse_8xx8rvfyw5nnt!App'
            # Keep Muse out of the way: minimize its window once it appears.
            for ($i = 0; $i -lt 15; $i++) {
                Start-Sleep -Seconds 2
                $museWindow = Get-AgentWindow @('muse')
                if ($museWindow) {
                    # Maximize first so it fills the sandbox when restored,
                    # then minimize it out of Pickle's way.
                    [void][SandboxProgress.Win32]::ShowWindow($museWindow.MainWindowHandle, 3)
                    Start-Sleep -Milliseconds 500
                    [void][SandboxProgress.Win32]::ShowWindow($museWindow.MainWindowHandle, 6)
                    Write-Step 'MUSE window maximized then minimized'
                    break
                }
            }
            if (-not $museWindow) {
                Write-Step "INFO windows: $(Get-VisibleWindowInfo)"
            }
        } catch {
            Write-Step "MUSE FAILED: $($_.Exception.Message)"
            Write-Step "MUSE stack: $($_.ScriptStackTrace)"
        }
    } else {
        Write-Step 'MUSE SKIPPED: winget step failed'
    }
    Write-Step 'DONE'
} catch {
    Write-Step "FAILED: $($_.Exception.Message)"
} finally {
    try { Stop-Transcript | Out-Null } catch { <# silent-log-exception: best effort cleanup #> }
    Write-Host '[sandbox] Press Enter to close this window.'
    [void](Read-Host)
}
'@
# 샌드박스 지역을 호스트와 같게 맞추기 위해 호스트 GeoId를 심는다.
# 호스트가 '세계'(39070)면 Store 소스가 거부하므로 한국(134)으로 대신한다.
$hostGeoId = (Get-WinHomeLocation).GeoId
if ($hostGeoId -eq 39070) { $hostGeoId = 134 }
$installScript = $installScript.Replace('__GEOID__', [string]$hostGeoId)

# =====================================================================
# 4단계: 샌드박스 설정 파일(.wsb) 내용
#   더블클릭하면 이 설정대로 샌드박스가 열린다
#   호스트 폴더를 샌드박스 안 C:\Users\WDAGUtilityAccount\sandbox로 공유하고, 열릴 때 3단계 스크립트를 실행한다
# =====================================================================
$wsbContent = @"
<Configuration>
  <VGpu>Enable</VGpu>
  <Networking>Enable</Networking>
  <MemoryInMB>8192</MemoryInMB>
  <ClipboardRedirection>Enable</ClipboardRedirection>
  <AudioInput>Disable</AudioInput>
  <VideoInput>Disable</VideoInput>
  <PrinterRedirection>Disable</PrinterRedirection>
  <MappedFolders>
    <MappedFolder>
      <HostFolder>$sandboxDir</HostFolder>
      <SandboxFolder>C:\Users\WDAGUtilityAccount\sandbox</SandboxFolder>
      <ReadOnly>false</ReadOnly>
    </MappedFolder>
  </MappedFolders>
  <LogonCommand>
    <Command>cmd.exe /c "reg add HKCU\Console /v DelegationConsole /t REG_SZ /d {B23D10C0-E52E-411E-9D5B-C09FDF709C7D} /f &amp; reg add HKCU\Console /v DelegationTerminal /t REG_SZ /d {B23D10C0-E52E-411E-9D5B-C09FDF709C7D} /f &amp; powershell.exe -ExecutionPolicy Bypass -File C:\Users\WDAGUtilityAccount\sandbox\install.ps1"</Command>
  </LogonCommand>
</Configuration>
"@

# =====================================================================
# 5단계: 이미 준비됐는지 검사
#   기능 켜짐 + 파일 2개 내용이 맞음 + 설치 파일 있음 -> 전부 맞으면 건너뛴다 (SKIP)
#   하나라도 빠졌으면 빠진 것만 아래에서 채운다
# =====================================================================
$feature = Get-WindowsOptionalFeature -Online -FeatureName 'Containers-DisposableClientVM' -ErrorAction SilentlyContinue
$featureOn = $feature -and $feature.State -eq 'Enabled'
function Test-FileContent([string]$Path, [string]$Expected) {
    if (-not (Test-Path -LiteralPath $Path)) { return $false }
    $actual = (Get-Content -LiteralPath $Path -Raw) -replace "`r`n", "`n"
    return $actual.TrimEnd() -eq ($Expected -replace "`r`n", "`n").TrimEnd()
}
$filesOk = (Test-FileContent $wsbPath $wsbContent) -and (Test-FileContent $installPath $installScript) -and
    (Test-FileContent $wingetDest (Get-Content -LiteralPath $wingetSrc -Raw)) -and
    (Test-FileContent $museDest (Get-Content -LiteralPath $museSrc -Raw)) -and
    (Test-FileContent $aliasDest (Get-Content -LiteralPath $aliasSrc -Raw)) -and
    (Test-FileContent $logDest (Get-Content -LiteralPath $logSrc -Raw)) -and
    (Test-FileContent $launcherPath $launcherScript)
$msixInDir = Get-ChildItem (Join-Path $sandboxDir '*.msix') -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1

$taskName = 'Sandbox'
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
$taskOk = $task -and ($task.Actions[0].Execute -match 'conhost\.exe$') -and
    ($task.Actions[0].Arguments -like '*--headless*') -and ($task.Actions[0].Arguments -like "*$launcherPath*") -and
    ($task.Triggers[0].CimClass.CimClassName -eq 'MSFT_TaskLogonTrigger')

# =====================================================================
# 8단계: Pickle 설치 파일(.msix) 최신으로 챙기기
#   pickle.com/download/windows가 최신 파일 주소를 알려 준다.
#   폴더에 같은 파일이 이미 있으면 받지 않고, 없거나 옛 버전이면 받는다.
#   사이트에 못 닿으면 다운로드 폴더의 최신 Pickle*.msix로 대신한다.
# =====================================================================
New-Item -ItemType Directory -Force $sandboxDir | Out-Null
$latestUrl = & curl.exe -s -o NUL -w '%{redirect_url}' 'https://pickle.com/download/windows'
$latestMsixName = if ($latestUrl) { Split-Path $latestUrl -Leaf }
if ($latestMsixName -and (-not $msixInDir -or $msixInDir.Name -ne $latestMsixName)) {
    Write-LogConsole 'setup-sandbox' "Downloading latest Pickle installer: $latestMsixName"
    & curl.exe -fL --progress-bar -o (Join-Path $sandboxDir $latestMsixName) 'https://pickle.com/download/windows'
    if ($LASTEXITCODE -ne 0) { throw "Downloading Pickle installer failed: exit code $LASTEXITCODE" }
    Get-ChildItem (Join-Path $sandboxDir 'Pickle*.msix') |
        Where-Object { $_.Name -ne $latestMsixName } |
        Remove-Item -Force
    $msixInDir = Get-Item (Join-Path $sandboxDir $latestMsixName)
} elseif (-not $msixInDir) {
    $downloadMsix = Get-ChildItem (Join-Path $env:USERPROFILE 'Downloads\Pickle*.msix') -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($downloadMsix) {
        Copy-Item -LiteralPath $downloadMsix.FullName -Destination $sandboxDir -Force
        Write-LogConsole 'setup-sandbox' "Copied installer into sandbox folder: $($downloadMsix.Name)"
        $msixInDir = Get-Item (Join-Path $sandboxDir $downloadMsix.Name)
    } else {
        Write-Host "No Pickle .msix found. Put one in $sandboxDir before opening the sandbox"
    }
}

if ($featureOn -and $filesOk -and $taskOk -and $msixInDir) {
    # 이미 준비된 뒤의 단독 재실행에서도 Sandbox 작업에 사용자 FA 권한이 있는지 맞춘다.
    $null = Grant-AutostartTaskAccess -TaskName @($taskName) -Module 'setup-sandbox'
    Write-LogConsole 'setup-sandbox' "Sandbox is ready, skipped: $wsbPath"
    $global:SetupStepSkipped = $true
    return
}

# =====================================================================
# 6단계: Windows Sandbox 기능 켜기
#   꺼져 있으면 관리자 권한으로 켠다. 켠 직후에는 재부팅해야 샌드박스가 열린다
# =====================================================================
if (-not $featureOn) {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $isAdmin = ([Security.Principal.WindowsPrincipal]$identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $isAdmin) {
        throw 'Windows Sandbox feature is off and this session is not administrator. Run setup as administrator to enable it'
    }
    Write-LogConsole 'setup-sandbox' 'Enabling Windows Sandbox feature (Containers-DisposableClientVM)'
    $result = Enable-WindowsOptionalFeature -Online -FeatureName 'Containers-DisposableClientVM' -All -NoRestart
    if ($result.RestartNeeded) {
        Write-Host 'Restart Windows once before opening the sandbox: the feature applies after reboot'
    }
}

# =====================================================================
# 7단계: 설정 파일 쓰기와 셋업 스크립트 사본 복사
#   3단계·4단계에서 만든 내용을 실제 파일로 저장한다
# =====================================================================
New-Item -ItemType Directory -Force $sandboxDir | Out-Null
Set-Content -LiteralPath $wsbPath -Value $wsbContent -Encoding utf8
Set-Content -LiteralPath $installPath -Value $installScript -Encoding utf8
Copy-Item -LiteralPath $wingetSrc -Destination $wingetDest -Force
Copy-Item -LiteralPath $museSrc -Destination $museDest -Force
Copy-Item -LiteralPath $aliasSrc -Destination $aliasDest -Force
Copy-Item -LiteralPath $logSrc -Destination $logDest -Force
Set-Content -LiteralPath $launcherPath -Value $launcherScript -Encoding utf8
if (-not (Test-Path -LiteralPath $windowConfigPath)) {
    @'
{
  "monitor": "primary",
  "position": "center",
  "widthRatio": 0.6,
  "heightRatio": 0.7
}
'@ | Set-Content -LiteralPath $windowConfigPath -Encoding utf8
}

# =====================================================================
# 9단계: 로그인할 때 자동으로 열리게 예약 작업 등록
#   로그인하면 샌드박스가 알아서 열린다. .wsb 더블클릭이 필요 없다.
#   이미 열려 있으면 Windows가 알아서 기존 창을 보여 준다.
# =====================================================================
if (-not $taskOk) {
    Register-AutostartTask -TaskName $taskName -Execute 'C:\Windows\System32\conhost.exe' `
        -Argument "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcherPath`"" -TriggerUser $env:USERNAME -LogonType Interactive
    Write-LogConsole 'setup-sandbox' "Registered logon task: $taskName"
}
# 단독 재실행으로 작업을 새로 등록한 경우에도 일반 권한에서 시작할 수 있게 사용자 FA 권한을 부여한다.
$null = Grant-AutostartTaskAccess -TaskName @($taskName) -Module 'setup-sandbox'

# =====================================================================
# 10단계: 완료 안내
#   다음 로그인부터 자동으로 열린다고 알려 준다
# =====================================================================
Write-LogConsole 'setup-sandbox' "Sandbox setup done: $wsbPath"
Write-Host 'The sandbox now opens automatically at logon. Sign in to Pickle and Muse inside it'
