# 유튜브 위젯 Chrome 내장 자동 PiP 일회성 설정 도우미.
# Chrome 설치 경로와 버전(내장 자동 PiP는 Chrome 134+)을 확인하고, 필요한 설정
# 페이지를 연다. 사용자 프로필 파일이나 확장을 직접 조작하지 않는다.
# -OpenSettings: chrome://settings/content/autoPictureInPicture (youtube.com 허용)
# -OpenFlags:    chrome://flags/#auto-picture-in-picture-on-window-occluded
param(
    [switch]$OpenSettings,
    [switch]$OpenFlags
)

$ErrorActionPreference = 'Stop'

$chrome = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $chrome) {
    Write-Output 'chrome: not found'
    exit 1
}

$versionText = 'unknown'
$major = 0
try {
    $versionText = [string](Get-Item -LiteralPath $chrome).VersionInfo.ProductVersion
    if ($versionText -match '^(\d+)') { $major = [int]$Matches[1] }
} catch { $null = $_ }

Write-Output "chrome: $chrome ($versionText)"
if ($major -ge 134) {
    Write-Output 'auto-pip media playback: built-in (Chrome 134+)'
} else {
    Write-Output 'auto-pip media playback: needs Chrome 134 or newer'
}
Write-Output 'settings: chrome://settings/content/autoPictureInPicture'
Write-Output 'flags: chrome://flags/#auto-picture-in-picture-on-window-occluded'
Write-Output 'steps: allow Automatic picture-in-picture for youtube.com (settings page or the site info icon on YouTube)'
Write-Output 'limit: Chrome built-in auto PiP fires on tab switch or window occlusion, not on minimize (hidden windows are ignored)'

$chromeArgs = @()
if ($OpenSettings) { $chromeArgs += 'chrome://settings/content/autoPictureInPicture' }
if ($OpenFlags) { $chromeArgs += 'chrome://flags/#auto-picture-in-picture-on-window-occluded' }
if ($chromeArgs.Count -gt 0) {
    Start-Process -FilePath $chrome -ArgumentList $chromeArgs
    Write-Output "opened: $($chromeArgs -join ', ')"
}
