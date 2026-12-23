#Requires -Version 5.1
<#
.SYNOPSIS
    Claude Code profile switcher for FreeLLMAPI and Codyssey (shared ~/.claude).
.DESCRIPTION
    Dot-source this script from your PowerShell $PROFILE:
        . "C:\path\to\silent_sdk\tools\claude-switch\claude-profiles.ps1"
    Then run:
        claude-free [args...]
        claude-codyssey [args...]
    Only process-level environment variables are changed per invocation so both
    modes share ~/.claude (skills, MCP, CLAUDE.md, history) without overwriting
    settings.json or leaving conflicting ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN.
#>

function Invoke-ClaudeProfile {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [ValidateSet("free", "codyssey")]
        [string]$ProfileName,

        [Parameter(ValueFromRemainingArguments = $true)]
        [string[]]$ClaudeArgs
    )

    $saved = @{}
    $keys = @(
        "ANTHROPIC_BASE_URL",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_MODEL",
        "ANTHROPIC_SMALL_FAST_MODEL",
        "CLAUDE_CODE_AUTO_MODE_SERVER"
    )
    foreach ($k in $keys) {
        $saved[$k] = [Environment]::GetEnvironmentVariable($k, "Process")
        Remove-Item "Env:$k" -ErrorAction SilentlyContinue
    }

    try {
        $repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
        $secretLoader = Join-Path $repoRoot "tools\bw-session\Get-SilentSecret.ps1"
        if (Test-Path $secretLoader) {
            . $secretLoader
        }

        if ($ProfileName -eq "free") {
            $baseUrl = "$env:FREELLMAPI_BASE_URL".Trim()
            if (-not $baseUrl -and (Get-Command Get-SilentDotEnvMap -ErrorAction SilentlyContinue)) {
                $dotEnv = Get-SilentDotEnvMap -Path (Join-Path $repoRoot ".env")
                if ($dotEnv.ContainsKey("FREELLMAPI_BASE_URL")) { $baseUrl = $dotEnv["FREELLMAPI_BASE_URL"] }
            }
            if (-not $baseUrl) {
                throw "FREELLMAPI_BASE_URL is not set. Add it to env or root .env (e.g. http://silent-nas.local:3001)."
            }
            $token = $env:FREELLMAPI_AUTH_TOKEN
            if (-not $token -and (Get-Command Get-SilentSecret -ErrorAction SilentlyContinue)) {
                $token = Get-SilentSecret -Name "FREELLMAPI_AUTH_TOKEN"
            }
            if (-not $token) {
                throw "FREELLMAPI_AUTH_TOKEN is not set. Add it to env, Bitwarden, or root .env."
            }
            $env:ANTHROPIC_BASE_URL = $baseUrl.TrimEnd("/")
            $env:ANTHROPIC_AUTH_TOKEN = $token
            $env:CLAUDE_CODE_AUTO_MODE_SERVER = "0"
            Write-Host "[claude-free] -> $env:ANTHROPIC_BASE_URL" -ForegroundColor Cyan
        }
        else {
            $baseUrl = if ($env:CODYSSEY_BASE_URL) { $env:CODYSSEY_BASE_URL } else { "https://copa.codyssey.kr" }
            $apiKey = $env:CODYSSEY_API_KEY
            if (-not $apiKey -and (Get-Command Get-SilentSecret -ErrorAction SilentlyContinue)) {
                $apiKey = Get-SilentSecret -Name "CODYSSEY_API_KEY"
            }
            if (-not $apiKey) {
                $settingsPath = Join-Path $HOME ".claude\settings.json"
                if (Test-Path $settingsPath) {
                    $settings = Get-Content $settingsPath -Raw | ConvertFrom-Json
                    if ($settings.env -and $settings.env.ANTHROPIC_API_KEY) {
                        $apiKey = $settings.env.ANTHROPIC_API_KEY
                    }
                }
            }
            if (-not $apiKey) {
                throw "CODYSSEY_API_KEY is not set (env, Bitwarden, .env, or ~/.claude/settings.json)."
            }
            $env:ANTHROPIC_BASE_URL = $baseUrl.TrimEnd("/")
            $env:ANTHROPIC_API_KEY = $apiKey
            $env:ANTHROPIC_MODEL = if ($env:CODYSSEY_MODEL) { $env:CODYSSEY_MODEL } else { "claude-opus-4-8" }
            $env:ANTHROPIC_SMALL_FAST_MODEL = if ($env:CODYSSEY_SMALL_FAST_MODEL) { $env:CODYSSEY_SMALL_FAST_MODEL } else { "claude-haiku-4" }
            Write-Host "[claude-codyssey] -> $env:ANTHROPIC_BASE_URL ($env:ANTHROPIC_MODEL)" -ForegroundColor Yellow
        }

        & claude @ClaudeArgs
    }
    finally {
        foreach ($k in $keys) {
            if ($null -eq $saved[$k]) {
                Remove-Item "Env:$k" -ErrorAction SilentlyContinue
            }
            else {
                [Environment]::SetEnvironmentVariable($k, $saved[$k], "Process")
            }
        }
    }
}

function Invoke-ClaudeFree {
    [CmdletBinding()]
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$ClaudeArgs)
    Invoke-ClaudeProfile -ProfileName "free" -ClaudeArgs $ClaudeArgs
}

function Invoke-ClaudeCodyssey {
    [CmdletBinding()]
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$ClaudeArgs)
    Invoke-ClaudeProfile -ProfileName "codyssey" -ClaudeArgs $ClaudeArgs
}

Set-Alias -Name claude-free -Value Invoke-ClaudeFree
Set-Alias -Name claude-codyssey -Value Invoke-ClaudeCodyssey
