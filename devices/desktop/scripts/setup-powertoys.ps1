# Setup the latest PowerToys (machine-wide x64) from GitHub releases. Run as admin.
# Telemetry: PowerToys telemetry follows the Windows diagnostic data setting; no separate module switch.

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
$heartbeatLib = Join-Path $PSScriptRoot '..\..\_shared\lib-heartbeat.ps1'
if (Test-Path -LiteralPath $heartbeatLib) { . $heartbeatLib }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# Installer logs go to the setup log folder (TEMP when run alone)
$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }

# PowerToys policies (HKLM\SOFTWARE\Policies\PowerToys, read by PowerToys at startup):
#   DoNotShowWhatsNewAfterUpdates: no "What's new" window on first run or after updates
#   ConfigureEnabledUtilityZoomIt: ZoomIt always enabled
$policy = 'HKLM:\SOFTWARE\Policies\PowerToys'
$ptData = "$env:LOCALAPPDATA\Microsoft\PowerToys"

# Already installed (machine-wide or per-user; the machine-wide installer fails over a per-user one)
$installed = (Test-Path "$env:ProgramFiles\PowerToys\PowerToys.exe") -or (Test-Path "$env:LOCALAPPDATA\PowerToys\PowerToys.exe")
$values = Get-ItemProperty $policy -ErrorAction SilentlyContinue
$configured = $values.DoNotShowWhatsNewAfterUpdates -eq 1 -and $values.ConfigureEnabledUtilityZoomIt -eq 1 -and
    (Test-Path "$ptData\oobe_settings.json")
if ($installed -and $configured) {
    # PowerToys keeps itself up to date
    Write-LogConsole 'setup-powertoys' 'PowerToys is already installed and configured, skipped'
    $global:SetupStepSkipped = $true
    return
}

# Settings first, so the installer's first launch already sees them
if (-not (Test-Path $policy)) { New-Item $policy | Out-Null }
Set-ItemProperty $policy DoNotShowWhatsNewAfterUpdates 1 -Type DWord
Set-ItemProperty $policy ConfigureEnabledUtilityZoomIt 1 -Type DWord

# Skip the welcome (OOBE) window that opens on first run when this file is missing
New-Item -ItemType Directory -Force $ptData | Out-Null
Set-Content "$ptData\oobe_settings.json" '{"openedAtFirstLaunch":true}' -Encoding Ascii

if ($installed) {
    Write-LogConsole 'setup-powertoys' 'PowerToys is already installed, settings applied'
    return
}

$release = Invoke-RestMethod https://api.github.com/repos/microsoft/PowerToys/releases/latest -UseBasicParsing
$asset = $release.assets | Where-Object name -match '^PowerToysSetup-[\d.]+-x64\.exe$' | Select-Object -First 1
$exe = "$env:TEMP\$($asset.name)"
Write-LogConsole 'setup-powertoys' "Downloading $(Split-Path $exe -Leaf)"
& curl.exe -fL --progress-bar -o $exe $asset.browser_download_url
if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }

$p = Wait-ProcessWithHeartbeat -FilePath $exe -ArgumentList "/quiet /norestart /log `"$logDir\powertoys-install.log`"" -Label 'installing PowerToys'
if ($p.ExitCode -notin 0, 3010) { throw "PowerToys installer failed: exit code $($p.ExitCode)" }
Write-LogConsole 'setup-powertoys' "PowerToys $($release.tag_name) setup done"
