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
        claude-default [args...]  (settings.json env 게이트웨이 키 제거 후 원본 실행)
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

        Push-Location $repoRoot
        try {
            & claude @ClaudeArgs
        }
        finally {
            Pop-Location
        }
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

function Restore-ClaudeDefaultSetting {
    [CmdletBinding()]
    param(
        [string]$SettingsPath = (Join-Path $HOME ".claude\settings.json")
    )

    # 원본 Claude Code로 복구: settings.json env에 박힌 게이트웨이 주소·키를 지운다.
    # 지우기 전에 같은 폴더에 시각 붙은 백업을 남긴다.
    if (-not (Test-Path -LiteralPath $SettingsPath)) {
        Write-Host "[claude-default] settings.json 없음: $SettingsPath" -ForegroundColor Yellow
        return
    }
    $settings = Get-Content -LiteralPath $SettingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $settings.env) {
        Write-Host "[claude-default] env 블록 없음, 이미 원본 상태입니다." -ForegroundColor Green
        return
    }
    $removeKeys = @(
        "ANTHROPIC_BASE_URL",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_MODEL",
        "ANTHROPIC_SMALL_FAST_MODEL",
        "CLAUDE_CODE_AUTO_MODE_SERVER"
    )
    $present = @($removeKeys | Where-Object { $settings.env.PSObject.Properties.Name -contains $_ })
    if ($present.Count -eq 0) {
        Write-Host "[claude-default] 지울 키 없음, 이미 원본 상태입니다." -ForegroundColor Green
        return
    }
    $backupPath = "$SettingsPath.bak-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
    Copy-Item -LiteralPath $SettingsPath -Destination $backupPath
    foreach ($k in $present) {
        $settings.env.PSObject.Properties.Remove($k)
    }
    $json = $settings | ConvertTo-Json -Depth 20
    [System.IO.File]::WriteAllText($SettingsPath, $json, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "[claude-default] 원본 복구 완료, 지운 키: $($present -join ', ')" -ForegroundColor Green
    Write-Host "[claude-default] 백업: $backupPath" -ForegroundColor Green
}

function Invoke-ClaudeDefault {
    [CmdletBinding()]
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$ClaudeArgs)
    Restore-ClaudeDefaultSetting
    $keys = @(
        "ANTHROPIC_BASE_URL",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_MODEL",
        "ANTHROPIC_SMALL_FAST_MODEL",
        "CLAUDE_CODE_AUTO_MODE_SERVER"
    )
    $saved = @{}
    foreach ($k in $keys) {
        $saved[$k] = [Environment]::GetEnvironmentVariable($k, "Process")
        Remove-Item "Env:$k" -ErrorAction SilentlyContinue
    }
    try {
        Write-Host "[claude-default] -> api.anthropic.com (원본)" -ForegroundColor Green
        Push-Location $repoRoot
        try {
            & claude @ClaudeArgs
        }
        finally {
            Pop-Location
        }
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
Set-Alias -Name claude-default -Value Invoke-ClaudeDefault
