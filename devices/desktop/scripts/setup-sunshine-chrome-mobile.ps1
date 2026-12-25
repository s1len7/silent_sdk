# Sunshine 세로 확장 모니터에서 폰 페이지가 기본으로 뜨는 Chrome 전용 프로필과 바탕화면 바로가기를 만든다.
# 기존 Chrome 프로필은 건드리지 않는다. 실행 옵션으로 Android user agent를 고정한다.

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'

$profileDir = Join-Path $env:LOCALAPPDATA 'ChromeMobileSunshine'
$shortcutPath = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Chrome-Mobile-Sunshine.lnk'
$userAgent = 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36'
$arguments = "--user-data-dir=`"$profileDir`" --user-agent=`"$userAgent`" --window-size=480,640"

# Chrome 실행 파일 위치 후보. 검사 대상이 하나도 없으면 통과가 아니라 실패다.
$chromeCandidates = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe"
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe"
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
)
$chrome = $chromeCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $chrome) {
    throw "Chrome not found. Checked: $($chromeCandidates -join '; ')"
}

function Get-ShortcutState {
    if (-not (Test-Path -LiteralPath $shortcutPath)) { return $null }
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    return [pscustomobject]@{
        TargetPath       = $shortcut.TargetPath
        Arguments        = $shortcut.Arguments
        WorkingDirectory = $shortcut.WorkingDirectory
    }
}

function Test-ShortcutMatch {
    param($State)
    if (-not $State) { return $false }
    return ($State.TargetPath -eq $chrome) -and
           ($State.Arguments -eq $arguments) -and
           ($State.WorkingDirectory -eq $profileDir)
}

# 다시 실행 시: 전용 프로필 폴더와 바로가기가 모두 같으면 건너뜀
if ((Test-Path -LiteralPath $profileDir) -and (Test-ShortcutMatch (Get-ShortcutState))) {
    Write-LogConsole 'setup-sunshine-chrome-mobile' "Chrome mobile profile for Sunshine already set up, skipped: $shortcutPath"
    $global:SetupStepSkipped = $true
    return
}

if (-not (Test-Path -LiteralPath $profileDir)) {
    New-Item -ItemType Directory -Path $profileDir | Out-Null
    Write-LogConsole 'setup-sunshine-chrome-mobile' "Created profile folder: $profileDir"
}

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $chrome
$shortcut.Arguments = $arguments
$shortcut.WorkingDirectory = $profileDir
$shortcut.Description = 'Chrome mobile page for Sunshine portrait monitor'
$shortcut.Save()
Write-LogConsole 'setup-sunshine-chrome-mobile' "Created shortcut: $shortcutPath"

# 만든 뒤 다시 읽어 검증한다. 검사 항목이 비면 통과가 아니다.
$checks = @(
    @{ Name = 'profile folder'; Ok = (Test-Path -LiteralPath $profileDir) }
    @{ Name = 'shortcut match'; Ok = (Test-ShortcutMatch (Get-ShortcutState)) }
)
$failed = @($checks | Where-Object { -not $_.Ok })
if ($checks.Count -eq 0 -or $failed.Count -gt 0) {
    throw "Verification failed: $($failed.Name -join ', ')"
}
Write-LogConsole 'setup-sunshine-chrome-mobile' 'Chrome mobile profile for Sunshine setup done'
