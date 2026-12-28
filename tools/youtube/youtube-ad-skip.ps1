# 유튜브 광고 스킵 감시 (silent-tray 서브기능).
# Chrome 유튜브 창의 건너뛰기 버튼을 UIAutomation으로 주기적으로 찾아
# InvokePattern으로 클릭한다. 포커스·화면을 뺏지 않는다.
# -Once: 한 번만 검사하고 종료한다 (검증용). 설정은 tray-config.json의
# youtube.adSkip { enabled, pollSeconds }에서 읽는다.
param(
    [string]$ConfigPath = '',
    [switch]$Once
)

$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = Split-Path -Parent (Split-Path -Parent $scriptDir)
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')
if (-not $ConfigPath) { $ConfigPath = Join-Path $scriptDir '..\silent-tray\tray-config.json' }

function Get-AdSkipConfig {
    $cfg = @{ pollSeconds = 1 }
    try {
        $json = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($json.youtube -and $json.youtube.adSkip -and $json.youtube.adSkip.pollSeconds) {
            $cfg.pollSeconds = [Math]::Max(1, [int]$json.youtube.adSkip.pollSeconds)
        }
    } catch { $null = $_ }
    return $cfg
}

# 싱글톤: 파일 잠금 (트레이와 같은 방식, 세션 범위 뮤텍스 금지)
if (-not $Once) {
    try {
        $script:lock = [System.IO.File]::Open(
            (Join-Path $scriptDir 'youtube-ad-skip.lock'),
            [System.IO.FileMode]::OpenOrCreate,
            [System.IO.FileAccess]::ReadWrite,
            [System.IO.FileShare]::None)
    } catch [System.IO.IOException] {
        Write-LogConsole 'silent-tray' 'youtube ad-skip watcher already running, exiting'
        return
    }
}

Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$skipPattern = '^건너뛰기$|^광고 건너뛰기$|^Skip ad$|^Skip Ads$|^Skip$'

function Invoke-AdSkipOnce {
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $chromeCond = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ClassNameProperty, 'Chrome_WidgetWin_1')
    $btnCond = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::Button)
    $clicked = 0
    foreach ($win in $root.FindAll([System.Windows.Automation.TreeScope]::Children, $chromeCond)) {
        # VS Code 등 Electron 창도 같은 클래스라 유튜브 Chrome 창만 본다
        if ($win.Current.Name -notmatch 'YouTube - Chrome$') { continue }
        foreach ($btn in $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, $btnCond)) {
            if ($btn.Current.Name -match $skipPattern -and $btn.Current.IsEnabled) {
                try {
                    $invoke = $btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
                    $invoke.Invoke()
                    $clicked++
                    Write-LogConsole 'silent-tray' "youtube ad skipped button=$($btn.Current.Name)"
                } catch { $null = $_ }
            }
        }
    }
    return $clicked
}

if ($Once) {
    $n = Invoke-AdSkipOnce
    Write-Output "youtube ad-skip once: clicked=$n"
    return
}

Write-LogConsole 'silent-tray' 'youtube ad-skip watcher started'
while ($true) {
    try { [void](Invoke-AdSkipOnce) } catch { Write-LogConsole 'silent-tray' "WARN ad-skip error=$($_.Exception.Message)" }
    Start-Sleep -Seconds (Get-AdSkipConfig).pollSeconds
}
