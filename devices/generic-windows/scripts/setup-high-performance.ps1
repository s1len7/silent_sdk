# Set the built-in High performance power plan. Run as admin.
# Applies the plan immediately; the previous plan GUID is logged and no backup is kept.
# Revert with: powercfg /setactive 381b4222-f694-41f0-9685-ff5bb260df2e (Balanced)
# Windows 10 only (all editions/builds, incl. IoT LTSC); Windows 11 skips.

# silent-log: status lines go through Write-LogConsole; fall back to plain
# Write-Host output when the helper is not available (standalone copy).
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLog = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLog -and (Test-Path -LiteralPath $silentLog)) { . $silentLog }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
    Remove-Variable silentLog -ErrorAction SilentlyContinue
}

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Test-Windows10 {
    param()
    $osPath = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
    if (-not (Test-Path $osPath)) { return $false }
    $os = Get-ItemProperty -Path $osPath -Name 'ProductName' -ErrorAction SilentlyContinue
    if ($null -eq $os -or [string]::IsNullOrWhiteSpace($os.ProductName)) { return $false }
    return ($os.ProductName -like 'Windows 10*')
}

if (-not (Test-Windows10)) {
    $os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -Name 'ProductName' -ErrorAction SilentlyContinue
    Write-LogConsole 'setup-high-performance' "Skipping: Windows 10 only ($($os.ProductName)); Windows 11 is not configured by this step"
    $global:SetupStepSkipped = $true
    return
}

$highPerformanceGuid = '8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c'

function Invoke-Powercfg {
    param([string[]]$Arguments)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $output = powercfg @Arguments 2>&1
        $exitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previous
    }
    [pscustomobject]@{ Output = @($output); ExitCode = $exitCode }
}

function Get-ActiveSchemeGuid {
    param($Result)
    if ($Result.ExitCode -ne 0) { throw "powercfg /getactivescheme failed: exit code $($Result.ExitCode)" }
    $text = $Result.Output -join "`n"
    if ($text -notmatch 'GUID:\s*([0-9a-fA-F-]{36})') { throw 'Active power plan not found in powercfg output' }
    $Matches[1].ToLower()
}

$active = Invoke-Powercfg @('/getactivescheme')
$activeGuid = Get-ActiveSchemeGuid $active
if ($activeGuid -eq $highPerformanceGuid) {
    Write-LogConsole 'setup-high-performance' 'High performance power plan is already active, skipped'
    $global:SetupStepSkipped = $true
    return
}

$set = Invoke-Powercfg @('/setactive', $highPerformanceGuid)
if ($set.ExitCode -ne 0) { throw "powercfg /setactive failed: exit code $($set.ExitCode)" }

$after = Invoke-Powercfg @('/getactivescheme')
$afterGuid = Get-ActiveSchemeGuid $after
if ($afterGuid -ne $highPerformanceGuid) { throw "High performance plan is not active (active: $afterGuid)" }
Write-LogConsole 'setup-high-performance' "High performance plan activated (previous: $activeGuid)"
