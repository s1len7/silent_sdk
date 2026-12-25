# Setup a local OpenClaw Gateway (loopback, token auth, Tailscale Serve for phones) with free models and automatic fallbacks. Run as admin.
# Official installer script (installs Node.js when missing, then the OpenClaw CLI; -NoOnboard) -> onboard (Gateway as the "OpenClaw Gateway" scheduled task)
# -> default model and fallbacks -> optional OpenRouter and Gemini API keys from Vaultwarden
# -> Tailscale Serve for the phone apps (only when Tailscale is logged in with HTTPS certificates enabled).
# Docs: https://docs.openclaw.ai/install

[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSAvoidUsingPositionalParameters', '', Justification = 'OpenClaw CLI arguments are passed through as remaining arguments')]
param()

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
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
$taskName = 'OpenClaw Gateway'
. (Join-Path $PSScriptRoot 'lib-agent-rules.ps1')

$repoRoot = Split-Path (Split-Path (Split-Path $PSScriptRoot))
. (Join-Path $repoRoot 'tools\bw-session\bw-session.ps1')
$bwSession = $env:BW_SESSION
if (-not $bwSession) { $bwSession = Read-BwSession }
$apiKey = $null
$geminiKey = $null
if ($bwSession -and (Test-BwSession $bwSession)) {
    $apiKey = Get-BwValue 'OPENROUTER_API_KEY' $bwSession
    $geminiKey = Get-BwValue 'GEMINI_API_KEY' $bwSession
    if (-not $apiKey) { Write-Warning 'Vaultwarden item OPENROUTER_API_KEY is missing or empty; OpenRouter authentication skipped.' }
    if (-not $geminiKey) { Write-Warning 'Vaultwarden item GEMINI_API_KEY is missing or empty; Gemini authentication skipped.' }
} else {
    Write-Warning 'Bitwarden CLI is unavailable or the vault is locked; optional provider authentication skipped.'
}

# Models tried in order when one hits its free quota (429) or is overloaded: the first is the default, the rest are fallbacks.
# OpenRouter free models share 50 requests/day; Gemini free quotas are per model, so each Gemini model adds its own.
# All tested with free answers and tool calling (2026-10-31). OpenRouter stays first also without a key (install only).
$models = @()
if ($apiKey -or -not $geminiKey) { $models += 'openrouter/openrouter/free' }
if ($geminiKey) { $models += 'google/gemini-3.6-flash', 'google/gemini-3.5-flash', 'google/gemini-3.5-flash-lite' }
$model = $models[0]
$fallbacks = @($models | Select-Object -Skip 1)

# openclaw stores the OpenRouter router shortened (openrouter/openrouter/free -> openrouter/free)
function Get-StoredModel($id) { $id -replace '^openrouter/openrouter/', 'openrouter/' }

# Node.js and npm global bin in this session too (a fresh install only updates PATH for new processes)
foreach ($dir in "$env:ProgramFiles\nodejs", "$env:APPDATA\npm") {
    if (($env:Path -split ';') -notcontains $dir) { $env:Path = "$dir;$env:Path" }
}

# Run openclaw and return its output; throws on a non-zero exit code.
# 'Continue' here: under 'Stop', Windows PowerShell 5.1 turns any stderr line (e.g. a Node.js warning) into a terminating error
function Invoke-OpenClaw {
    param([Parameter(ValueFromRemainingArguments)][string[]]$Arguments)
    $ErrorActionPreference = 'Continue'
    $out = & openclaw @Arguments 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE -ne 0) { throw "openclaw $($Arguments -join ' ') failed: exit code $LASTEXITCODE`n$($out -join "`n")" }
    $out
}

# Save a provider API key, passed on stdin so it does not show up in process lists (output is not shown: it may echo the key)
function Save-ApiKey($provider, $key) {
    $ErrorActionPreference = 'Continue'
    $key | & openclaw models auth paste-api-key --provider $provider 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Saving the $provider API key failed: exit code $LASTEXITCODE" }
}

# Value of a config path, or '' when unset or when the CLI or config is not usable yet
function Get-OpenClawConfig($path) {
    try { ((Invoke-OpenClaw -Arguments config get $path) -join '').Trim().Trim('"') } catch { '' }
}

function Test-Cli { [bool](Get-Command openclaw -ErrorAction SilentlyContinue) }
function Test-Gateway {
    schtasks /query /tn $taskName 2>&1 | Out-Null
    ($LASTEXITCODE -eq 0) -and (Get-OpenClawConfig gateway.bind) -eq 'loopback'
}
function Test-Model {
    $stored = Get-OpenClawConfig agents.defaults.model.fallbacks
    $storedFallbacks = if ($stored) { @($stored | ConvertFrom-Json) } else { @() }
    ((Get-OpenClawConfig agents.defaults.model.primary) -eq (Get-StoredModel $model)) -and
        (($storedFallbacks -join ',') -eq (($fallbacks | ForEach-Object { Get-StoredModel $_ }) -join ','))
}
# True when the provider's Vaultwarden item is empty (nothing to save) or a profile is already saved for it
function Test-Key($provider, $key) {
    if (-not $key) { return $true }
    try { (Invoke-OpenClaw -Arguments models auth list --provider $provider --json) -join '' -match "`"${provider}:" } catch { $false }
}
# MagicDNS name with an HTTPS certificate, or '' when Tailscale is missing, logged out or has HTTPS certificates off
function Get-TailscaleDomain {
    if (-not (Get-Command tailscale -ErrorAction SilentlyContinue)) { return '' }
    $ErrorActionPreference = 'Continue'
    try {
        $status = (& tailscale status --json 2>$null) -join "`n" | ConvertFrom-Json
        if ($status.BackendState -eq 'Running' -and $status.CertDomains) { return @($status.CertDomains)[0] }
    } catch { Write-Verbose 'Tailscale status lookup failed; treating Serve as unavailable.' }
    ''
}
# True when Serve is on, or when Tailscale cannot serve yet (nothing to do until it can)
function Test-Tailscale {
    (-not (Get-TailscaleDomain)) -or (Get-OpenClawConfig gateway.tailscale.mode) -eq 'serve'
}
function Test-ChatApi { (Get-OpenClawConfig gateway.http.endpoints.chatCompletions.enabled) -eq 'true' }

if ((Test-Cli) -and (Test-Gateway) -and (Test-Model) -and (Test-Key openrouter $apiKey) -and (Test-Key google $geminiKey) -and (Test-Tailscale) -and (Test-ChatApi)) {
    # OpenClaw is updated by running the official installer again
    Write-LogConsole 'setup-openclaw-gateway' 'Local OpenClaw Gateway is already set up, skipped'
    if (-not (Invoke-AgentRules 'OpenClaw')) { $global:SetupStepSkipped = $true }
    return
}

# 1. Node.js and the OpenClaw CLI only when the CLI is missing: a later step being incomplete is no reason
# to upgrade a working install (an upgrade can restart or disable the running Gateway).
# The official installer detects Node.js and installs it when missing, so no winget or npm step is needed here.
if (-not (Test-Cli)) {
    New-Item -ItemType Directory -Force $logDir | Out-Null
    $installLog = Join-Path $logDir 'openclaw-install.log'
    $installer = Join-Path $logDir 'openclaw-install.ps1'
    $stopwatch = [Diagnostics.Stopwatch]::StartNew()
    Write-LogConsole 'setup-openclaw-gateway' '[1/7] Downloading the official OpenClaw installer (https://openclaw.ai/install.ps1)'
    & curl.exe -fL --progress-bar -o $installer 'https://openclaw.ai/install.ps1'
    if ($LASTEXITCODE -ne 0) { throw "Downloading the OpenClaw installer failed: exit code $LASTEXITCODE" }
    Write-LogConsole 'setup-openclaw-gateway' '[1/7] Installing OpenClaw (official installer, -NoOnboard; onboarding runs in the next step)'
    # Child process: the installer may call exit, which must not end the whole setup.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "& ([scriptblock]::Create((Get-Content -Raw '$installer'))) -NoOnboard" 2>&1 | Tee-Object -FilePath $installLog
        $exitCode = $LASTEXITCODE
    } finally { $ErrorActionPreference = $previous }
    $stopwatch.Stop()
    if ($exitCode -ne 0) { throw "OpenClaw installer failed: exit code $exitCode (log: $installLog)" }
    Write-LogConsole 'setup-openclaw-gateway' ("[1/7] OpenClaw installer done in {0:n1}s (log: {1})" -f $stopwatch.Elapsed.TotalSeconds, $installLog)
    # A fresh Node.js or CLI install only updates PATH for new processes; refresh this session too.
    foreach ($dir in "$env:ProgramFiles\nodejs", "$env:APPDATA\npm") {
        if (($env:Path -split ';') -notcontains $dir) { $env:Path = "$dir;$env:Path" }
    }
    if (-not (Test-Cli)) { throw "openclaw command not found after install (log: $installLog). Open a new terminal and run this step again" }
    Invoke-OpenClaw -Arguments --version | Select-Object -Last 1

    # A config left by an older OpenClaw can fail validation after an install; doctor migrates it
    try { Invoke-OpenClaw -Arguments config validate | Out-Null } catch {
        Write-LogConsole 'setup-openclaw-gateway' 'Repairing the existing OpenClaw config (openclaw doctor --fix)'
        Invoke-OpenClaw -Arguments doctor --fix --non-interactive | Out-Null
    }
}

# 2. Onboard: Gateway on loopback with token auth, installed as a scheduled task; channels and skills are set up later
if (-not (Test-Gateway)) {
    Write-LogConsole 'setup-openclaw-gateway' '[2/7] Running openclaw onboard (loopback + token, scheduled task)'
    Invoke-OpenClaw -Arguments onboard --non-interactive --accept-risk --mode local --flow quickstart `
        --auth-choice skip --gateway-bind loopback --gateway-auth token --install-daemon `
        --skip-channels --skip-skills --skip-search --skip-ui --suppress-gateway-token-output | Out-Null
    if (-not (Test-Gateway)) { throw "Gateway was not set up (scheduled task '$taskName', gateway.bind=loopback)" }
}

# 2. Default model and fallbacks (the list is rebuilt so the order always matches)
if (-not (Test-Model)) {
    Write-LogConsole 'setup-openclaw-gateway' "[3/7] Setting the default model to $model, fallbacks: $(if ($fallbacks) { $fallbacks -join ', ' } else { 'none' })"
    Invoke-OpenClaw -Arguments models set $model | Out-Null
    Invoke-OpenClaw -Arguments models fallbacks clear | Out-Null
    foreach ($fallback in $fallbacks) { Invoke-OpenClaw -Arguments models fallbacks add $fallback | Out-Null }
}

# 2. OpenRouter API key
if ($apiKey -and -not (Test-Key openrouter $apiKey)) {
    Write-LogConsole 'setup-openclaw-gateway' '[4/7] Saving the OpenRouter API key'
    Save-ApiKey openrouter $apiKey
}

# 2. Gemini API key: needed by the google/* default model and fallbacks set in step 3
if ($geminiKey -and -not (Test-Key google $geminiKey)) {
    Write-LogConsole 'setup-openclaw-gateway' '[5/7] Saving the Gemini API key'
    Save-ApiKey google $geminiKey
    # The running Gateway only picks up new provider settings after a restart
    Write-LogConsole 'setup-openclaw-gateway' 'Restarting the Gateway to apply the Gemini provider settings'
    Invoke-OpenClaw -Arguments gateway restart | Out-Null
}

# 2. Tailscale Serve: the Gateway stays on loopback and Tailscale serves it over HTTPS (wss) inside the tailnet,
# which the iOS/Android apps need for full access; plain LAN ws:// would only get limited access
$domain = Get-TailscaleDomain
if (-not $domain) {
    Write-LogConsole 'setup-openclaw-gateway' '[6/7] Tailscale is not installed, not logged in or has HTTPS certificates off; phone apps cannot connect yet. Run this step again after setting it up.'
} elseif (-not (Test-Tailscale)) {
    # The Gateway restarts by itself after this config change
    Write-LogConsole 'setup-openclaw-gateway' "[6/7] Enabling Tailscale Serve: https://$domain"
    Invoke-OpenClaw -Arguments config set gateway.tailscale.mode serve | Out-Null
}

# 2. OpenAI-compatible /v1/chat/completions: Home Assistant (Extended OpenAI Conversation on the NAS) talks to
# the agent through it over Tailscale Serve. The Gateway token is required, so the endpoint stays off the LAN
if (-not (Test-ChatApi)) {
    Write-LogConsole 'setup-openclaw-gateway' '[7/7] Enabling the OpenAI-compatible HTTP endpoint (/v1/chat/completions)'
    Invoke-OpenClaw -Arguments config set gateway.http.endpoints.chatCompletions.enabled true | Out-Null
}

Write-LogConsole 'setup-openclaw-gateway' 'Local OpenClaw Gateway setup done: ws://localhost:18789 (loopback, token auth)'
if ($domain) { Write-Host "Phone apps: wss://$domain (pair with: openclaw qr)" }
[void](Invoke-AgentRules 'OpenClaw')
