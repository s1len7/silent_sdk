# 클립보드 값을 출력하지 않고 Vaultwarden 항목으로 저장한다.
# 항목 이름과 사용자 이름은 키 이름, 비밀번호 칸에 값 (silent_sdk 비밀값 양식).
param(
    [Parameter(Mandatory = $true)][string]$Name,
    [switch]$DryRun,
    [string]$LogFile
)

$ErrorActionPreference = 'Continue'
$script:LogFile = $LogFile
$script:RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
. (Join-Path $script:RepoRoot 'tools\silent-log\silent-log.ps1')
function Write-Step {
    param([string]$Message)
    Write-LogConsole 'bw-session' $Message
    if ($script:LogFile) {
        try { Write-LogfmtFile -Path $script:LogFile -Level 'info' -Msg $Message -Fields ([ordered]@{ module = 'bw-session' }) } catch { Write-Verbose "Log write failed: $_" }
    }
}
trap {
    $msg = $_.Exception.Message -replace 'https?://\S+', '[url]'
    Write-Step "error: $($msg.Substring(0, [Math]::Min(200, $msg.Length)))"
    exit 1
}
[Console]::OutputEncoding = [Text.Encoding]::UTF8

. "$env:USERPROFILE\silent_sdk\tools\bw-session\bw-session.ps1"
Get-BwSession | Out-Null
if (-not $env:BW_SESSION) { throw 'bw session unavailable' }

$clip = (Get-Clipboard -Raw)
if ($null -eq $clip) { $clip = '' }
$clip = $clip.Trim()
$formatOk = ($clip.Length -ge 50) -and ($clip -notmatch '\s')
Write-Step "clipboard length=$($clip.Length) formatOk=$formatOk"

function ConvertFrom-BwJson {
    param([object[]]$Lines)
    $text = ($Lines -join "`n")
    $a = $text.IndexOf('['); $b = $text.IndexOf('{')
    $start = if ($a -lt 0) { $b } elseif ($b -lt 0) { $a } else { [Math]::Min($a, $b) }
    if ($start -lt 0) { throw 'bw output has no JSON' }
    return ($text.Substring($start) | ConvertFrom-Json)
}

function Invoke-BwJson {
    param([string[]]$BwArgs)
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        $out = & bw @BwArgs --session $env:BW_SESSION 2>$null
        if ($LASTEXITCODE -eq 0 -and $out) {
            try { return ConvertFrom-BwJson $out } catch { Write-Verbose 'bw json parse failed, retrying' }
        }
        Start-Sleep -Seconds 2
    }
    throw "bw $($BwArgs[0]) $($BwArgs[1]) failed after 3 attempts"
}

$found = @()
$found = @((Invoke-BwJson @('list', 'items', '--search', $Name)) | Where-Object { $_.name -eq $Name })
Write-Step "existing item count=$($found.Count)"

if ($DryRun) {
    Write-Step 'dry run: nothing written, clipboard kept'
    return
}
if (-not $formatOk) { throw 'clipboard value does not look like a token' }

try {
    if ($found.Count -gt 0) {
        $item = Invoke-BwJson @('get', 'item', $found[0].id)
        if (-not $item.login) { $item | Add-Member -NotePropertyName login -NotePropertyValue ([pscustomobject]@{}) }
        $item.login | Add-Member -NotePropertyName username -NotePropertyValue $Name -Force
        $item.login | Add-Member -NotePropertyName password -NotePropertyValue $clip -Force
        $encoded = ($item | ConvertTo-Json -Depth 10 -Compress) | & bw encode 2>$null
        $result = $encoded | & bw edit item $found[0].id --session $env:BW_SESSION 2>&1
        if ($LASTEXITCODE -ne 0) { throw "bw edit item failed: $(($result | Where-Object { $_ -match 'Error|Invalid|failed' -and $_ -notmatch 'ServerConfig' } | Select-Object -First 1) -replace 'https?://\S+', '[url]' -replace '[\w.-]+\.duckdns\.org', '[host]')" }
        Write-Step "updated item $Name"
    }
    else {
        $item = Invoke-BwJson @('get', 'template', 'item')
        $item.type = 1
        $item.name = $Name
        $item | Add-Member -NotePropertyName login -NotePropertyValue ([pscustomobject]@{ username = $Name; password = $clip }) -Force
        $encoded = ($item | ConvertTo-Json -Depth 10 -Compress) | & bw encode 2>$null
        $result = $encoded | & bw create item --session $env:BW_SESSION 2>&1
        if ($LASTEXITCODE -ne 0) { throw "bw create item failed: $(($result | Where-Object { $_ -match 'Error|Invalid|failed' -and $_ -notmatch 'ServerConfig' } | Select-Object -First 1) -replace 'https?://\S+', '[url]' -replace '[\w.-]+\.duckdns\.org', '[host]')" }
        Write-Step "created item $Name"
    }
}
catch {
    # 플랜 B: bw 쓰기가 막히면 저장소 루트 .env에 저장한다 (Get-SilentSecret 폴백 경로).
    Write-Step "bw write failed, falling back to .env"
    $envPath = "$env:USERPROFILE\silent_sdk\.env"
    $lines = @()
    if (Test-Path $envPath) { $lines = @(Get-Content $envPath -Encoding UTF8) }
    $script:replaced = $false
    $lines = @($lines | ForEach-Object {
        if ($_ -match "^$Name=") { $script:replaced = $true; "$Name=$clip" } else { $_ }
    })
    if (-not $script:replaced) { $lines += "$Name=$clip" }
    Set-Content -Path $envPath -Value $lines -Encoding UTF8
    Write-Step "saved to .env as $Name (plan B)"
}

$clip = $null
Set-Clipboard -Value ' '
Write-Step 'clipboard cleared'
