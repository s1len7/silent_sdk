# silent-hub 오류 표시 정본(공유 저장소) 쓰기 헬퍼 — Windows 트레이·브리지 런처용.
# Python core_errors.py와 같은 파일(tmp\hub-errors.json)과 형식을 쓴다:
#   { "<source>": { "source": "<source>", "error": "<마스킹 요약>", "at": <unix 초> } }
# 오류 표시는 팝업(MessageBox·풍선·오류 창) 대신 로그와 TUI 상태 화면(core_errors.status_errors)으로만 한다.
$script:HubErrorsMaxAgeSeconds = 900
$script:HubErrorsMax = 30

function Get-HubErrorStorePath {
    param([string]$RepoRoot = '')
    if (-not $RepoRoot) {
        $RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
    }
    return (Join-Path (Join-Path $RepoRoot 'tmp') 'hub-errors.json')
}

function ConvertTo-HubErrorText {
    param([string]$Text, [int]$Limit = 240)
    $clean = [string]$Text
    $clean = [regex]::Replace($clean, '(?i)(\bBearer\s+)([A-Za-z0-9._~+/=-]{4,})', '${1}***')
    $clean = [regex]::Replace($clean, '(?i)([?&](?:t|token|key|api_key)=)([^&#\s]+)', '${1}***')
    $clean = [regex]::Replace($clean, '(?i)(\b(?:access_token|refresh_token|token|api[_-]?key|secret|password|passwd|pwd)\b["'']?\s*[=:]\s*["'']?)([^"''\s&,;]+)', '${1}***')
    $clean = [regex]::Replace($clean, '(?i)(\bauthorization\b["'']?\s*[=:]\s*["'']?)(?!Bearer\b)([^"''\s&,;]+)', '${1}***')
    $clean = [regex]::Replace($clean, '(?i)((?:토큰|비밀번호|패스워드|시크릿)\s*[:=]\s*)(\S+)', '${1}***')
    $clean = [regex]::Replace($clean, '\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b', '***')
    $clean = [regex]::Replace($clean, '\bsk-[A-Za-z0-9_-]{16,}\b', '***')
    $clean = [regex]::Replace($clean, '([\r\n\t]+)', ' ')
    $clean = $clean.Trim()
    if ($Limit -gt 0 -and $clean.Length -gt $Limit) { $clean = $clean.Substring(0, $Limit) }
    return $clean
}

function Read-HubErrorStore {
    param([string]$Path)
    $entries = @{}
    try {
        if (-not (Test-Path -LiteralPath $Path)) { return $entries }
        $raw = Get-Content -LiteralPath $Path -Raw -Encoding UTF8 -ErrorAction Stop
        if (-not $raw -or -not $raw.Trim()) { return $entries }
        $data = $raw | ConvertFrom-Json -ErrorAction Stop
        if ($null -eq $data) { return $entries }
        $now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        foreach ($prop in $data.PSObject.Properties) {
            $value = $prop.Value
            if ($null -eq $value -or $null -eq $value.error) { continue }
            $at = 0
            try { $at = [double]$value.at } catch { $at = 0 }
            if (($now - $at) -gt $script:HubErrorsMaxAgeSeconds) { continue }
            $src = [string]$prop.Name
            $entries[$src] = @{ source = $src; error = [string]$value.error; at = $at }
        }
    } catch { $entries = @{} }
    return $entries
}

function Save-HubErrorStore {
    param([hashtable]$Entries, [string]$Path)
    $out = @{}
    foreach ($key in $Entries.Keys) { $out[$key] = $Entries[$key] }
    $json = $out | ConvertTo-Json -Depth 4 -Compress
    $tmp = "$Path.$PID.tmp"
    [System.IO.File]::WriteAllText($tmp, $json, (New-Object System.Text.UTF8Encoding($false)))
    Move-Item -LiteralPath $tmp -Destination $Path -Force
}

function Write-HubError {
    # 오류 하나를 공유 저장소(tmp\hub-errors.json)에 기록한다. TUI 상태 화면이 같은 파일을 읽는다.
    param(
        [Parameter(Mandatory = $true)][string]$Source,
        [Parameter(Mandatory = $true)][string]$Message,
        [string]$RepoRoot = ''
    )
    try {
        $path = Get-HubErrorStorePath -RepoRoot $RepoRoot
        $dir = Split-Path -Parent $path
        if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
        $entries = Read-HubErrorStore -Path $path
        $src = $Source.Trim()
        if (-not $src) { $src = 'error' }
        if ($entries.ContainsKey($src)) { $entries.Remove($src) }
        $entries[$src] = @{
            source = $src
            error = (ConvertTo-HubErrorText -Text $Message)
            at = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        }
        if ($entries.Count -gt $script:HubErrorsMax) {
            $drop = @($entries.Keys | Sort-Object { $entries[$_].at } | Select-Object -First ($entries.Count - $script:HubErrorsMax))
            foreach ($key in $drop) { $entries.Remove($key) }
        }
        Save-HubErrorStore -Entries $entries -Path $path
    } catch { $null = $_ }
}

function Clear-HubError {
    # 성공으로 해소된 오류를 공유 저장소에서 지운다(다음 TUI 상태 표시에서 사라진다).
    param([Parameter(Mandatory = $true)][string]$Source, [string]$RepoRoot = '')
    try {
        $path = Get-HubErrorStorePath -RepoRoot $RepoRoot
        if (-not (Test-Path -LiteralPath $path)) { return }
        $entries = Read-HubErrorStore -Path $path
        $src = $Source.Trim()
        if (-not $entries.ContainsKey($src)) { return }
        $entries.Remove($src)
        Save-HubErrorStore -Entries $entries -Path $path
    } catch { $null = $_ }
}
