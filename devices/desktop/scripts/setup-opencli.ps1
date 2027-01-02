# Setup OpenCLI (https://github.com/jackwener/OpenCLI) with OpenCLIApp, the install the project recommends for Windows.
# The app bundles the OpenCLI runtime, manages the `opencli` command and its updates, and installs the agent skills
# into ~/.agents/skills, which OpenClaw also loads. The npm package (@jackwener/opencli) is meant for CLI-only servers.
# The app creates the `opencli` command from its System page; this module writes the same shim itself:
# %APPDATA%\npm\opencli.cmd running the app's bundled node and CLI entry, so app updates carry over.
# Docs: https://github.com/jackwener/OpenCLI#quick-start

$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($repoRoot) { Join-Path $repoRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
$heartbeatLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-heartbeat.ps1' }
if (Test-Path -LiteralPath $heartbeatLib) { . $heartbeatLib }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$appExe = "$env:LOCALAPPDATA\OpenCLIApp\opencli-app.exe"
# The app's own update manifest: latest version and installer URL per platform
$manifestUrl = 'https://opencli.info/download/latest.json'
$extensionId = 'ildkmabpimmkaediidaifkhjpohdnifk'
$extensionUrl = "https://chromewebstore.google.com/detail/opencli/$extensionId"

function Test-Command { [bool](Get-Command opencli -ErrorAction SilentlyContinue) }

# Browser Bridge extension in any Chrome profile; only a hint, it is installed from the Chrome Web Store by hand
function Write-ExtensionHint {
    $profiles = Get-ChildItem "$env:LOCALAPPDATA\Google\Chrome\User Data" -Directory -ErrorAction SilentlyContinue
    if (-not ($profiles | Where-Object { Test-Path "$($_.FullName)\Extensions\$extensionId" })) {
        Write-Warning "OpenCLI Browser Bridge extension not found in Chrome. Install it for browser commands: $extensionUrl"
    }
}

# Exception: OpenCLIApp installs the opencli-browser skill globally into
# ~/.agents/skills itself; opencli skills has no install/add command (only
# list/read, checked --help), so there is no project-scope route. The skill
# body is not committed from here.
# opencli-browser agent skill under ~/.agents/skills
$opencliBrowserSkillDir = Join-Path $HOME '.agents\skills\opencli-browser'
$opencliBrowserSkillFile = Join-Path $opencliBrowserSkillDir 'SKILL.md'

if (Test-Path $opencliBrowserSkillFile) {
    Write-LogConsole 'setup-opencli' 'opencli-browser skill is already installed, skipped.'
} else {
    Write-Warning "opencli-browser skill is not installed at $opencliBrowserSkillFile. Install it with 'opencli skills add opencli-browser' or via OpenCLIApp."
}

if (Test-Command) {
    Write-LogConsole 'setup-opencli' 'OpenCLI is already set up (opencli command found), skipped. Updates: OpenCLIApp tray menu'
    Write-ExtensionHint
    $global:SetupStepSkipped = $true
    return
}

# 1. OpenCLIApp (per-user install, silent)
if (-not (Test-Path $appExe)) {
    $manifest = Invoke-RestMethod $manifestUrl -UseBasicParsing -TimeoutSec 30
    $url = $manifest.platforms.'windows-x86_64'.url
    if (-not $url) { throw "No Windows installer in $manifestUrl" }
    $exe = "$env:TEMP\OpenCLIApp-setup.exe"
    Write-LogConsole 'setup-opencli' "[1/2] Installing OpenCLIApp $($manifest.version)"
    Write-LogConsole 'setup-opencli' "Downloading $(Split-Path $exe -Leaf)"
    & curl.exe -fL --progress-bar -o $exe $url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
    $p = Wait-ProcessWithHeartbeat -FilePath $exe -ArgumentList '/S' -Label 'installing OpenCLI'
    if ($p.ExitCode -ne 0) { throw "OpenCLIApp installer failed: exit code $($p.ExitCode)" }
    if (-not (Test-Path $appExe)) { throw "opencli-app.exe not found after install: $appExe" }
}

# 2. opencli command shim (what the app's System page would create)
$nodeExe = "$env:LOCALAPPDATA\OpenCLIApp\node_modules\node\bin\node.exe"
$cliMain = "$env:LOCALAPPDATA\OpenCLIApp\node_modules\@jackwener\opencli\dist\src\main.js"
if (-not (Test-Path $nodeExe) -or -not (Test-Path $cliMain)) {
    throw "OpenCLIApp runtime not found: $nodeExe / $cliMain"
}
$shimDir = "$env:APPDATA\npm"
New-Item -ItemType Directory -Force $shimDir | Out-Null
$shim = Join-Path $shimDir 'opencli.cmd'
Set-Content $shim "@echo off`r`n`"$nodeExe`" `"$cliMain`" %*" -Encoding ASCII
Write-LogConsole 'setup-opencli' "[2/2] opencli command shim written: $shim"
if (($env:Path -split ';') -notcontains $shimDir) { $env:Path = "$shimDir;$env:Path" }
& $shim --version
if ($LASTEXITCODE -ne 0) { throw "opencli shim failed: exit code $LASTEXITCODE" }
Write-ExtensionHint
Write-LogConsole 'setup-opencli' 'OpenCLI setup done'
