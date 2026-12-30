# Chrome 확장 강제 설치: uBlock Origin Lite(광고 차단) + SponsorBlock(협찬 구간 건너뛰기).
# 정책(ExtensionInstallForcelist)으로 등록하면 Chrome이 웹스토어에서 받아 설치·갱신한다.
# Telemetry: 두 확장 모두 텔레메트리 없음. SponsorBlock은 구간 조회 시 영상 ID를 서버에 보낸다(기능상 필수).
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\\..\\..\\tools\\silent-log\\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}
$ErrorActionPreference = 'Stop'
$extensions = @(
    'ddkjiahejlhfcafbddmgiahcphecmpfh;https://clients2.google.com/service/update2/crx'  # uBlock Origin Lite
    'mnjggcdmjocbbbhaepdhchncahnbgone;https://clients2.google.com/service/update2/crx'  # SponsorBlock
)
$key = 'HKCU:\Software\Policies\Google\Chrome\ExtensionInstallForcelist'
if (-not (Test-Path $key)) { New-Item -Path $key -Force | Out-Null }
$existing = @()
(Get-Item $key).Property | ForEach-Object { $existing += (Get-ItemProperty $key).$_ }
$added = 0
foreach ($ext in $extensions) {
    if ($existing -contains $ext) { continue }
    $next = 1
    while ((Get-Item $key).Property -contains "$next") { $next++ }
    New-ItemProperty -Path $key -Name "$next" -Value $ext -PropertyType String -Force | Out-Null
    $added++
}
if ($added -eq 0) {
    Write-LogConsole 'setup-chrome-extensions' 'extensions already registered, skipped'
    $global:SetupStepSkipped = $true
} else {
    Write-LogConsole 'setup-chrome-extensions' "registered $added extension(s); Chrome installs them on next policy reload"
}
