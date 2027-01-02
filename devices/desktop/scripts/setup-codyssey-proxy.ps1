# Install and run the Claude Code proxy (unified Anthropic + OpenAI proxy to the Codyssey gateway).
# Reads CODYSSEY_OPENAI_API_KEY from a Vaultwarden item (skipped when unavailable).
# Installs the codyssey-proxy tool (pip, editable from the repo), writes ~/.codyssey-proxy/.env,
# registers an auto-start entry, and points Claude Code (~/.claude/settings.json) at the proxy.
# Claude Code must be installed (~/.claude exists) for the settings update; proxy still installs otherwise.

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
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

. (Join-Path $repoRoot 'tools\bw-session\bw-session.ps1')
. (Join-Path $repoRoot 'tools\shared\lib-python.ps1')
$session = $env:BW_SESSION
if (-not $session) { $session = Read-BwSession }
if (-not $session -or -not (Test-BwSession $session)) {
    Write-Warning 'Bitwarden CLI is unavailable or the vault is locked; Codyssey proxy skipped.'
    $global:SetupStepSkipped = $true
    return
}

$openaiKey = Get-BwValue 'CODYSSEY_OPENAI_API_KEY' $session

if (-not $openaiKey) {
    Write-Warning 'Vaultwarden item CODYSSEY_OPENAI_API_KEY is missing or empty; Codyssey proxy skipped.'
    $global:SetupStepSkipped = $true
    return
}

# Python must be available (run setup-python.ps1 first)
$python = Resolve-PythonExe
if (-not $python) {
    Write-LogConsole 'setup-codyssey-proxy' "python not found, skipped. Run setup-python first."
    $global:SetupStepSkipped = $true
    return
}
$pyExe = $python.Exe
$pyArgs = @($python.Args)

$proxyDir = Join-Path $HOME '.codyssey-proxy'
if (-not (Test-Path $proxyDir)) { New-Item -ItemType Directory -Path $proxyDir -Force | Out-Null }

# Install the tool (editable from repo)
$prevEAP = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
& $pyExe @pyArgs -m pip install -e (Join-Path $repoRoot 'tools\codyssey\codyssey-proxy') --quiet 2>$null | Out-Null
$pipExit = $LASTEXITCODE
$ErrorActionPreference = $prevEAP
if ($pipExit -ne 0) { throw "pip install codyssey-proxy failed (exit $pipExit)" }

# Write .env
$envPath = Join-Path $proxyDir '.env'
$envContent = @"
CODYSSEY_BASE_URL=https://copa.codyssey.kr
CODYSSEY_OPENAI_API_KEY=$openaiKey
BIG_MODEL=claude-opus-4-8
SMALL_MODEL=claude-haiku-4
PROXY_HOST=localhost
PROXY_PORT=8082
"@
[IO.File]::WriteAllText($envPath, $envContent, (New-Object Text.UTF8Encoding($false)))

# Launcher that runs the proxy hidden
$launcher = Join-Path $proxyDir 'run-proxy.ps1'
$launcherExe = $python.Exe.Replace("'", "''")
$launcherPrefix = ''
foreach ($prefixArg in $pyArgs) { $launcherPrefix += " '" + $prefixArg.Replace("'", "''") + "'" }
$launcherContent = @"
`$env:PYTHONIOENCODING = 'utf-8'
Set-Location '$proxyDir'
& '$launcherExe'$launcherPrefix -m codyssey_proxy 2>&1 | Out-Null
"@
[IO.File]::WriteAllText($launcher, $launcherContent, (New-Object Text.UTF8Encoding($false)))

# Auto-start via Startup folder
$startup = [Environment]::GetFolderPath('Startup')
$shortcutPath = Join-Path $startup 'Codyssey Proxy.lnk'
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut($shortcutPath)
$sc.TargetPath = 'conhost.exe'
$sc.Arguments = "--headless powershell.exe -ExecutionPolicy Bypass -File `"$launcher`""
$sc.WorkingDirectory = $proxyDir
$sc.Save()

# Start now if not running
$running = $false
try {
    $t = Test-NetConnection -ComputerName localhost -Port 8082 -WarningAction SilentlyContinue
    $running = $t.TcpTestSucceeded
} catch { $running = $false }
if (-not $running) {
    Start-Process conhost.exe -ArgumentList "--headless powershell.exe -ExecutionPolicy Bypass -File `"$launcher`""
    Start-Sleep -Seconds 4
}

# Update Claude Code settings to use the proxy
$claudeHome = "$HOME\.claude"
$settingsPath = "$claudeHome\settings.json"
if (Test-Path $claudeHome) {
    function Read-JsonFile($path) {
        if (-not (Test-Path $path)) { return $null }
        $text = [IO.File]::ReadAllText($path)
        if (-not $text.Trim()) { return $null }
        try { $text | ConvertFrom-Json } catch { throw "Invalid JSON in ${path}: $($_.Exception.Message)" }
    }
    $settings = Read-JsonFile $settingsPath
    if (-not $settings) { $settings = [pscustomobject]@{} }
    $envObj = $settings.PSObject.Properties['env']
    if (-not $envObj) {
        $settings | Add-Member -NotePropertyName env -NotePropertyValue ([pscustomobject]@{}) -Force
        $envObj = $settings.PSObject.Properties['env']
    }
    $envObj.Value | Add-Member -NotePropertyName ANTHROPIC_BASE_URL -NotePropertyValue 'http://localhost:8082' -Force
    $envObj.Value | Add-Member -NotePropertyName ANTHROPIC_MODEL -NotePropertyValue 'claude-opus-4-8' -Force
    $envObj.Value | Add-Member -NotePropertyName ANTHROPIC_SMALL_FAST_MODEL -NotePropertyValue 'claude-haiku-4' -Force
    $envObj.Value | Add-Member -NotePropertyName ANTHROPIC_DEFAULT_SONNET_MODEL -NotePropertyValue 'claude-sonnet-4-5' -Force
    $envObj.Value | Add-Member -NotePropertyName ANTHROPIC_DEFAULT_HAIKU_MODEL -NotePropertyValue 'claude-haiku-4' -Force
    $envObj.Value | Add-Member -NotePropertyName ANTHROPIC_DEFAULT_OPUS_MODEL -NotePropertyValue 'claude-opus-4-8' -Force
    [IO.File]::WriteAllText($settingsPath, ($settings | ConvertTo-Json -Depth 20), (New-Object Text.UTF8Encoding($false)))
    Write-LogConsole 'setup-codyssey-proxy' "Claude Code settings updated to use the local proxy."
} else {
    Write-LogConsole 'setup-codyssey-proxy' "Claude Code not installed ($claudeHome not found); settings not updated. Run setup-claude-settings after installing Claude Code."
}

Write-LogConsole 'setup-codyssey-proxy' "Codyssey proxy installed and running on http://localhost:8082"