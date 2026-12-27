#Requires -Version 5.1
<#
.SYNOPSIS
    Claude Code profile switcher for FreeLLMAPI, Codyssey and Aclide (shared ~/.claude).
.DESCRIPTION
    Dot-source this script from your PowerShell $PROFILE:
        . "C:\path\to\silent_sdk\tools\claude-switch\claude-profiles.ps1"
    Then run:
        claude-freellmapi [args...]
        claude-codyssey [args...]
        claude-aclide [args...]
        claude-default [args...]  (settings.json env 게이트웨이 키 제거 후 원본 실행)
    Only process-level environment variables are changed per invocation so both
    modes share ~/.claude (skills, MCP, CLAUDE.md, history) without overwriting
    settings.json or leaving conflicting ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN.
#>

$script:ClaudeSwitchRepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$script:SilentLogPath = Join-Path $script:ClaudeSwitchRepoRoot "tools\silent-log\silent-log.ps1"
if (Test-Path -LiteralPath $script:SilentLogPath) {
    . $script:SilentLogPath
}
else {
    function Write-LogConsole([string]$Module, [string]$Msg) {
        Write-Host "$(Get-Date -Format 'yyyy-MM-dd HH:MM:ss.fff') [silent_sdk][$Module] $Msg"
    }
}

function Write-ClaudeSwitchLog([string]$Module, [string]$Msg) {
    Write-LogConsole -Module $Module -Msg $Msg
}

function Resolve-FreeLlmConfig {
    param([Parameter(Mandatory = $true)][string]$RepoRoot)

    $secretLoader = Join-Path $RepoRoot "tools\bw-session\Get-SilentSecret.ps1"
    if (Test-Path $secretLoader) {
        . $secretLoader
    }

    $baseUrl = "$env:FREELLMAPI_BASE_URL".Trim()
    if (-not $baseUrl -and (Get-Command Get-SilentDotEnvMap -ErrorAction SilentlyContinue)) {
        $dotEnv = Get-SilentDotEnvMap -Path (Join-Path $RepoRoot ".env")
        if ($dotEnv.ContainsKey("FREELLMAPI_BASE_URL")) { $baseUrl = $dotEnv["FREELLMAPI_BASE_URL"] }
    }
    . (Join-Path $RepoRoot "devices\_shared\lib-sdk-prefix.ps1")
    if ($baseUrl.Contains("<synology>")) { $baseUrl = $baseUrl.Replace("<synology>", (Get-SdkPrefix $RepoRoot)) }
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

    return @{
        BaseUrl = $baseUrl.TrimEnd("/")
        Token   = $token
    }
}

function Set-ClaudeFreellmapiSetting {
    [CmdletBinding(SupportsShouldProcess)]
    param(
        [string]$SettingsPath
    )

    $repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
    if (-not $SettingsPath) {
        $SettingsPath = Join-Path $repoRoot ".claude\settings.json"
    }

    if (-not $PSCmdlet.ShouldProcess($SettingsPath, "Update env for FreeLLMAPI")) {
        return
    }

    $cfg = Resolve-FreeLlmConfig -RepoRoot $repoRoot
    $settingsDir = Split-Path -Parent $SettingsPath
    if (-not (Test-Path -LiteralPath $settingsDir)) {
        New-Item -ItemType Directory -Path $settingsDir -Force | Out-Null
    }

    if (Test-Path -LiteralPath $SettingsPath) {
        $backupPath = "$SettingsPath.bak-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
        Copy-Item -LiteralPath $SettingsPath -Destination $backupPath
        $settings = Get-Content -LiteralPath $SettingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
        Write-ClaudeSwitchLog -Module "claude-freellmapi" -Msg "backup: $backupPath"
    }
    else {
        $settings = [PSCustomObject]@{}
    }

    if (-not $settings.PSObject.Properties["env"] -or $null -eq $settings.env) {
        $settings | Add-Member -NotePropertyName "env" -NotePropertyValue ([PSCustomObject]@{}) -Force
    }

    $removeKeys = @("ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "ANTHROPIC_SMALL_FAST_MODEL")
    foreach ($k in $removeKeys) {
        if ($settings.env.PSObject.Properties.Name -contains $k) {
            $settings.env.PSObject.Properties.Remove($k)
        }
    }

    $settings.env | Add-Member -NotePropertyName "ANTHROPIC_BASE_URL" -NotePropertyValue $cfg.BaseUrl -Force
    $settings.env | Add-Member -NotePropertyName "ANTHROPIC_AUTH_TOKEN" -NotePropertyValue $cfg.Token -Force
    $settings.env | Add-Member -NotePropertyName "CLAUDE_CODE_AUTO_MODE_SERVER" -NotePropertyValue "0" -Force

    $json = $settings | ConvertTo-Json -Depth 20
    [System.IO.File]::WriteAllText($SettingsPath, $json, (New-Object System.Text.UTF8Encoding($false)))

    Write-ClaudeSwitchLog -Module "claude-freellmapi" -Msg "settings updated: $SettingsPath"
    Write-ClaudeSwitchLog -Module "claude-freellmapi" -Msg "ANTHROPIC_BASE_URL = $($cfg.BaseUrl)"
    Write-ClaudeSwitchLog -Module "claude-freellmapi" -Msg "ANTHROPIC_AUTH_TOKEN = (set from env/bw/.env, length=$($cfg.Token.Length))"
    Write-ClaudeSwitchLog -Module "claude-freellmapi" -Msg "CLAUDE_CODE_AUTO_MODE_SERVER = 0 (removed ANTHROPIC_API_KEY/MODEL overrides)"
}

function Resolve-CodysseyConfig {
    param([Parameter(Mandatory = $true)][string]$RepoRoot)

    $secretLoader = Join-Path $RepoRoot "tools\bw-session\Get-SilentSecret.ps1"
    if (Test-Path $secretLoader) {
        . $secretLoader
    }

    $baseUrl = if ($env:CODYSSEY_BASE_URL) { $env:CODYSSEY_BASE_URL } else { "https://copa.codyssey.kr" }
    $apiKey = $env:CODYSSEY_API_KEY
    if (-not $apiKey -and (Get-Command Get-SilentSecret -ErrorAction SilentlyContinue)) {
        $apiKey = Get-SilentSecret -Name "CODYSSEY_API_KEY"
    }
    if (-not $apiKey) {
        foreach ($candidate in @(
            (Join-Path $RepoRoot ".claude\settings.json"),
            (Join-Path $HOME ".claude\settings.json")
        )) {
            if (Test-Path $candidate) {
                $settings = Get-Content $candidate -Raw -Encoding UTF8 | ConvertFrom-Json
                if ($settings.env -and $settings.env.ANTHROPIC_API_KEY) {
                    $apiKey = $settings.env.ANTHROPIC_API_KEY
                    break
                }
            }
        }
    }
    if (-not $apiKey) {
        throw "CODYSSEY_API_KEY is not set (env, Bitwarden, .env, or settings.json)."
    }

    return @{
        BaseUrl        = $baseUrl.TrimEnd("/")
        ApiKey         = $apiKey
        Model          = if ($env:CODYSSEY_MODEL) { $env:CODYSSEY_MODEL } else { "claude-opus-4-8" }
        SmallFastModel = if ($env:CODYSSEY_SMALL_FAST_MODEL) { $env:CODYSSEY_SMALL_FAST_MODEL } else { "claude-haiku-4" }
    }
}

function Set-ClaudeCodysseySetting {
    [CmdletBinding(SupportsShouldProcess)]
    param(
        [string]$SettingsPath
    )

    $repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
    if (-not $SettingsPath) {
        $SettingsPath = Join-Path $repoRoot ".claude\settings.json"
    }

    if (-not $PSCmdlet.ShouldProcess($SettingsPath, "Update env for Codyssey")) {
        return
    }

    $cfg = Resolve-CodysseyConfig -RepoRoot $repoRoot
    $settingsDir = Split-Path -Parent $SettingsPath
    if (-not (Test-Path -LiteralPath $settingsDir)) {
        New-Item -ItemType Directory -Path $settingsDir -Force | Out-Null
    }

    if (Test-Path -LiteralPath $SettingsPath) {
        $backupPath = "$SettingsPath.bak-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
        Copy-Item -LiteralPath $SettingsPath -Destination $backupPath
        $settings = Get-Content -LiteralPath $SettingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
        Write-ClaudeSwitchLog -Module "claude-codyssey" -Msg "backup: $backupPath"
    }
    else {
        $settings = [PSCustomObject]@{}
    }

    if (-not $settings.PSObject.Properties["env"] -or $null -eq $settings.env) {
        $settings | Add-Member -NotePropertyName "env" -NotePropertyValue ([PSCustomObject]@{}) -Force
    }

    foreach ($k in @("ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_AUTO_MODE_SERVER")) {
        if ($settings.env.PSObject.Properties.Name -contains $k) {
            $settings.env.PSObject.Properties.Remove($k)
        }
    }

    $settings.env | Add-Member -NotePropertyName "ANTHROPIC_BASE_URL" -NotePropertyValue $cfg.BaseUrl -Force
    $settings.env | Add-Member -NotePropertyName "ANTHROPIC_API_KEY" -NotePropertyValue $cfg.ApiKey -Force
    $settings.env | Add-Member -NotePropertyName "ANTHROPIC_MODEL" -NotePropertyValue $cfg.Model -Force
    $settings.env | Add-Member -NotePropertyName "ANTHROPIC_SMALL_FAST_MODEL" -NotePropertyValue $cfg.SmallFastModel -Force

    $json = $settings | ConvertTo-Json -Depth 20
    [System.IO.File]::WriteAllText($SettingsPath, $json, (New-Object System.Text.UTF8Encoding($false)))

    Write-ClaudeSwitchLog -Module "claude-codyssey" -Msg "settings updated: $SettingsPath"
    Write-ClaudeSwitchLog -Module "claude-codyssey" -Msg "ANTHROPIC_BASE_URL = $($cfg.BaseUrl)"
    Write-ClaudeSwitchLog -Module "claude-codyssey" -Msg "ANTHROPIC_API_KEY = (set from env/bw/.env/settings, length=$($cfg.ApiKey.Length))"
    Write-ClaudeSwitchLog -Module "claude-codyssey" -Msg "ANTHROPIC_MODEL = $($cfg.Model) / $($cfg.SmallFastModel)"
}

function Resolve-AclideConfig {
    param([Parameter(Mandatory = $true)][string]$RepoRoot)

    $secretLoader = Join-Path $RepoRoot "tools\bw-session\Get-SilentSecret.ps1"
    if (Test-Path $secretLoader) {
        . $secretLoader
    }

    $baseUrl = if ($env:ACLIDE_BASE_URL) { $env:ACLIDE_BASE_URL } else { "https://aclide.com" }
    $apiKey = $env:ACLIDE_API_KEY
    if (-not $apiKey -and (Get-Command Get-SilentSecret -ErrorAction SilentlyContinue)) {
        $apiKey = Get-SilentSecret -Name "FREELLMAPI_ACLIDE_API_KEY"
    }
    if (-not $apiKey) {
        throw "ACLIDE_API_KEY is not set (env, Bitwarden FREELLMAPI_ACLIDE_API_KEY, or .env)."
    }

    return @{
        BaseUrl        = $baseUrl.TrimEnd("/")
        ApiKey         = $apiKey
        Model          = if ($env:ACLIDE_MODEL) { $env:ACLIDE_MODEL } else { "aclide" }
        SmallFastModel = if ($env:ACLIDE_SMALL_FAST_MODEL) { $env:ACLIDE_SMALL_FAST_MODEL } else { "aclide" }
    }
}

function Set-ClaudeAclideSetting {
    [CmdletBinding(SupportsShouldProcess)]
    param(
        [string]$SettingsPath
    )

    $repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
    if (-not $SettingsPath) {
        $SettingsPath = Join-Path $repoRoot ".claude\settings.json"
    }

    if (-not $PSCmdlet.ShouldProcess($SettingsPath, "Update env for Aclide")) {
        return
    }

    $cfg = Resolve-AclideConfig -RepoRoot $repoRoot
    $settingsDir = Split-Path -Parent $SettingsPath
    if (-not (Test-Path -LiteralPath $settingsDir)) {
        New-Item -ItemType Directory -Path $settingsDir -Force | Out-Null
    }

    if (Test-Path -LiteralPath $SettingsPath) {
        $backupPath = "$SettingsPath.bak-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
        Copy-Item -LiteralPath $SettingsPath -Destination $backupPath
        $settings = Get-Content -LiteralPath $SettingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
        Write-ClaudeSwitchLog -Module "claude-aclide" -Msg "backup: $backupPath"
    }
    else {
        $settings = [PSCustomObject]@{}
    }

    if (-not $settings.PSObject.Properties["env"] -or $null -eq $settings.env) {
        $settings | Add-Member -NotePropertyName "env" -NotePropertyValue ([PSCustomObject]@{}) -Force
    }

    foreach ($k in @("ANTHROPIC_API_KEY", "CLAUDE_CODE_AUTO_MODE_SERVER")) {
        if ($settings.env.PSObject.Properties.Name -contains $k) {
            $settings.env.PSObject.Properties.Remove($k)
        }
    }

    $settings.env | Add-Member -NotePropertyName "ANTHROPIC_BASE_URL" -NotePropertyValue $cfg.BaseUrl -Force
    $settings.env | Add-Member -NotePropertyName "ANTHROPIC_AUTH_TOKEN" -NotePropertyValue $cfg.ApiKey -Force
    $settings.env | Add-Member -NotePropertyName "ANTHROPIC_MODEL" -NotePropertyValue $cfg.Model -Force
    $settings.env | Add-Member -NotePropertyName "ANTHROPIC_SMALL_FAST_MODEL" -NotePropertyValue $cfg.SmallFastModel -Force

    $json = $settings | ConvertTo-Json -Depth 20
    [System.IO.File]::WriteAllText($SettingsPath, $json, (New-Object System.Text.UTF8Encoding($false)))

    Write-ClaudeSwitchLog -Module "claude-aclide" -Msg "settings updated: $SettingsPath"
    Write-ClaudeSwitchLog -Module "claude-aclide" -Msg "ANTHROPIC_BASE_URL = $($cfg.BaseUrl)"
    Write-ClaudeSwitchLog -Module "claude-aclide" -Msg "ANTHROPIC_MODEL = $($cfg.Model) / $($cfg.SmallFastModel)"
}

function Invoke-ClaudeProfile {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [ValidateSet("free", "codyssey", "aclide")]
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
            $cfg = Resolve-FreeLlmConfig -RepoRoot $repoRoot
            $env:ANTHROPIC_BASE_URL = $cfg.BaseUrl
            $env:ANTHROPIC_AUTH_TOKEN = $cfg.Token
            $env:CLAUDE_CODE_AUTO_MODE_SERVER = "0"
            Write-ClaudeSwitchLog -Module "claude-freellmapi" -Msg "-> $env:ANTHROPIC_BASE_URL"
        }
        elseif ($ProfileName -eq "aclide") {
            $cfg = Resolve-AclideConfig -RepoRoot $repoRoot
            $env:ANTHROPIC_BASE_URL = $cfg.BaseUrl
            $env:ANTHROPIC_AUTH_TOKEN = $cfg.ApiKey
            $env:ANTHROPIC_MODEL = $cfg.Model
            $env:ANTHROPIC_SMALL_FAST_MODEL = $cfg.SmallFastModel
            Write-ClaudeSwitchLog -Module "claude-aclide" -Msg "-> $env:ANTHROPIC_BASE_URL ($env:ANTHROPIC_MODEL)"
        }
        else {
            $cfg = Resolve-CodysseyConfig -RepoRoot $repoRoot
            $env:ANTHROPIC_BASE_URL = $cfg.BaseUrl
            $env:ANTHROPIC_API_KEY = $cfg.ApiKey
            $env:ANTHROPIC_MODEL = $cfg.Model
            $env:ANTHROPIC_SMALL_FAST_MODEL = $cfg.SmallFastModel
            Write-ClaudeSwitchLog -Module "claude-codyssey" -Msg "-> $env:ANTHROPIC_BASE_URL ($env:ANTHROPIC_MODEL)"
        }

        # Aclide: project .claude/settings.json env (FreeLLMAPI/Codyssey gateway)
        # overrides process env, so load user settings only.
        if ($ProfileName -eq "aclide" -and $ClaudeArgs -notcontains "--setting-sources") {
            $ClaudeArgs = @("--setting-sources", "user") + $ClaudeArgs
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
    [CmdletBinding(SupportsShouldProcess)]
    param(
        [string]$SettingsPath
    )

    $repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
    if (-not $SettingsPath) {
        $SettingsPath = Join-Path $repoRoot ".claude\settings.json"
    }

    # 원본 Claude Code로 복구: settings.json env에 박힌 게이트웨이 주소·키를 지운다.
    # 지우기 전에 같은 폴더에 시각 붙은 백업을 남긴다.
    if (-not (Test-Path -LiteralPath $SettingsPath)) {
        Write-ClaudeSwitchLog -Module "claude-default" -Msg "settings.json 없음: $SettingsPath"
        return
    }
    if (-not $PSCmdlet.ShouldProcess($SettingsPath, "Remove gateway keys from env")) {
        return
    }
    $settings = Get-Content -LiteralPath $SettingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $settings.env) {
        Write-ClaudeSwitchLog -Module "claude-default" -Msg "env 블록 없음, 이미 원본 상태입니다."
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
        Write-ClaudeSwitchLog -Module "claude-default" -Msg "지울 키 없음, 이미 원본 상태입니다."
        return
    }
    $backupPath = "$SettingsPath.bak-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
    Copy-Item -LiteralPath $SettingsPath -Destination $backupPath
    foreach ($k in $present) {
        $settings.env.PSObject.Properties.Remove($k)
    }
    $json = $settings | ConvertTo-Json -Depth 20
    [System.IO.File]::WriteAllText($SettingsPath, $json, (New-Object System.Text.UTF8Encoding($false)))
    Write-ClaudeSwitchLog -Module "claude-default" -Msg "원본 복구 완료, 지운 키: $($present -join ', ')"
    Write-ClaudeSwitchLog -Module "claude-default" -Msg "백업: $backupPath"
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
        Write-ClaudeSwitchLog -Module "claude-default" -Msg "-> api.anthropic.com (원본)"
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

function Invoke-ClaudeFreellmapi {
    [CmdletBinding()]
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$ClaudeArgs)
    Invoke-ClaudeProfile -ProfileName "free" -ClaudeArgs $ClaudeArgs
}

function Invoke-ClaudeCodyssey {
    [CmdletBinding()]
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$ClaudeArgs)
    Invoke-ClaudeProfile -ProfileName "codyssey" -ClaudeArgs $ClaudeArgs
}

Set-Alias -Name claude-freellmapi -Value Invoke-ClaudeFreellmapi
function Invoke-ClaudeAclide {
    [CmdletBinding()]
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$ClaudeArgs)
    Invoke-ClaudeProfile -ProfileName "aclide" -ClaudeArgs $ClaudeArgs
}

Set-Alias -Name claude-codyssey -Value Invoke-ClaudeCodyssey
Set-Alias -Name claude-aclide -Value Invoke-ClaudeAclide
Set-Alias -Name claude-default -Value Invoke-ClaudeDefault
