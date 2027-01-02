# Optionally send failed setup logs to a configured receive-only HTTPS endpoint.
# ASCII-only (Windows PowerShell 5.1, no BOM). Design: docs/architecture/setup-log-reporting.md
# - Opt-in: shipping runs only when SILENT_INBOX_URL, SILENT_INBOX_TOKEN and
#   SILENT_SDK_LOG_PUBKEY (base64 RSA modulus of the recipient public key)
#   are all set (environment or repo .env). No endpoint, form id or key is
#   built in. Without that configuration the script skips quietly and the
#   local log stays on the machine.
# - Bundle: setup.log + *-install.log (secrets redacted) + meta.json, zipped,
#   AES-256 encrypted, key wrapped with the configured public key (encrypt-only).
# - The encrypted bundle is queued under %LOCALAPPDATA%\silent-sdk\log-queue
#   first and deleted only after the receipt echoes the same SHA-256.
# - Retries: immediate attempts and the next setup run. A logon scheduled
#   task is OFF by default; it is created only with -EnableLogonRetryTask
#   while the queue is non-empty and removes itself when the queue empties.
# - Integrity: Encrypt-then-MAC. Payload silent-log-v3 lines are header,
#   wrapped key, IV, ciphertext, HMAC-SHA256 tag. The MAC key is
#   SHA256(aesKey || 'silent-sdk-log-mac-v3'); the tag covers
#   ASCII header + IV + ciphertext and is verified before decryption.
# - Receipt hash: SHA-256 hex of the exact payload file bytes.
# - Optional fallback: if the endpoint fails after all retries and
#   SILENT_LOG_SENDM8_FORM is set, the same encrypted bundle goes once via
#   the anonymous sendm8 form. The queue file stays for the next retry.
#   Leave SILENT_LOG_SENDM8_FORM empty or 'off' to disable the fallback.
# Telemetry: none. This script is the user-consented setup log shipper itself.
# silent-log-exception: invoked by setup.ps1 for encrypted setup log upload.
# Ads: none.
param(
    [string]$LogDir = '',
    [string]$FailedSteps = '',
    [string]$Device = 'generic-windows',
    [switch]$RetryOnly,
    [switch]$EnableLogonRetryTask,
    [switch]$TestConfigured
)

$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

$ErrorActionPreference = 'Stop'
. (Join-Path $repoRoot 'tools\shared\lib-autostart.ps1')
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

. (Join-Path $repoRoot 'devices\_shared\lib-sdk-prefix.ps1')

# Read one key from the nearest .env walking up from this script. Never
# creates or edits the file.
function Get-DotEnvValue {
    param([Parameter(Mandatory)][string]$Name)
    $dir = $PSScriptRoot
    while ($dir) {
        $envFile = Join-Path $dir '.env'
        if (Test-Path -LiteralPath $envFile) {
            $pattern = "^\s*$([regex]::Escape($Name))\s*="
            $line = Get-Content -LiteralPath $envFile -ErrorAction SilentlyContinue |
                Where-Object { $_ -match $pattern } | Select-Object -First 1
            if ($line) {
                $value = ($line -replace $pattern, '').Trim()
                if (($value.StartsWith('"') -and $value.EndsWith('"')) -or
                    ($value.StartsWith("'") -and $value.EndsWith("'"))) {
                    $value = $value.Substring(1, $value.Length - 2)
                }
                if ($value) { return $value }
            }
        }
        $parent = Split-Path $dir -Parent
        if (-not $parent -or $parent -eq $dir) { break }
        $dir = $parent
    }
    return ''
}

# Log shipping is opt-in. Endpoint, write-only token and encryption public key
# come from the environment or the repo .env; nothing is built in. Without
# all three, shipping is skipped and only the local log stays on the machine.
$script:LogUrl = if ($env:SILENT_INBOX_URL) { $env:SILENT_INBOX_URL } else { Get-DotEnvValue 'SILENT_INBOX_URL' }
$script:LogToken = if ($env:SILENT_INBOX_TOKEN) { $env:SILENT_INBOX_TOKEN } else { Get-DotEnvValue 'SILENT_INBOX_TOKEN' }
$script:PublicKeyModulus = if ($env:SILENT_SDK_LOG_PUBKEY) { $env:SILENT_SDK_LOG_PUBKEY } else { Get-DotEnvValue 'SILENT_SDK_LOG_PUBKEY' }
$script:Sendm8Form = if ($env:SILENT_LOG_SENDM8_FORM) { $env:SILENT_LOG_SENDM8_FORM } else { Get-DotEnvValue 'SILENT_LOG_SENDM8_FORM' }
# .env.example template placeholder: fill the DDNS name from the repo folder name.
if ($script:LogUrl -and $script:LogUrl.Contains('<synology-ddns>')) {
    $script:LogUrl = $script:LogUrl.Replace('<synology-ddns>', (Get-LeetSdkPrefix $repoRoot))
}
# Debug session id left by setup-debug-inbox.ps1 (id only, no code), so the
# arrival notice can name the session. Stale ids older than 24h are ignored.
$script:DebugSession = ''
$sessionFile = Join-Path $env:LOCALAPPDATA 'silent-sdk\debug-session.json'
if (Test-Path $sessionFile) {
    try {
        $state = [IO.File]::ReadAllText($sessionFile) | ConvertFrom-Json
        $age = (Get-Date) - [datetime]$state.created
        if ($age -ge [timespan]::Zero -and $age -lt [timespan]::FromHours(24)) {
            $script:DebugSession = [string]$state.session
        }
    } catch { $script:DebugSession = '' }
}
$script:QueueDir = Join-Path $env:LOCALAPPDATA 'silent-sdk\log-queue'
$script:TaskName = 'silent-sdk-log-retry'
$script:EnableLogonRetryTask = [bool]$EnableLogonRetryTask
$script:Device = $Device
$script:ShippingConfigured = [bool]($script:LogUrl -and $script:LogToken -and $script:PublicKeyModulus)

if ($TestConfigured) {
    if ($script:ShippingConfigured) { Write-Output 'configured' } else { Write-Output 'not-configured' }
    return
}
if (-not $script:ShippingConfigured) {
    if (-not $RetryOnly -and $LogDir) {
        Write-Host "Setup log shipping skipped: not configured (log kept in $LogDir)"
    }
    return
}

function Protect-LogText([string]$Text) {
    $patterns = @(
        '(?i)((?:token|password|passwd|secret|api[_-]?key|authorization)\s*[:=]\s*)\S+',
        '(?i)(bearer\s+)\S+',
        '(ghp_|github_pat_|gho_|sk-|AKIA)[A-Za-z0-9_\-]{8,}'
    )
    foreach ($p in $patterns) {
        $Text = [regex]::Replace($Text, $p, '$1<redacted>')
    }
    return $Text
}

function Get-ReceiptCode {
    $chars = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    $bytes = New-Object byte[] 8
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
}

function Get-Sha256Hex([byte[]]$Bytes) {
    $sha = [Security.Cryptography.SHA256]::Create()
    return ([BitConverter]::ToString($sha.ComputeHash($Bytes))).Replace('-', '').ToLower()
}

function Get-LocalIp {
    # Default-gateway interface first, then any non-link-local IPv4.
    try {
        $cfg = Get-NetIPConfiguration -ErrorAction Stop |
            Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } |
            Select-Object -First 1
        if ($cfg) { return ($cfg.IPv4Address | Select-Object -First 1).IPAddress }
    } catch { Write-Verbose "Local IP lookup failed: $_" }
    try {
        $addr = [Net.Dns]::GetHostAddresses($env:COMPUTERNAME) |
            Where-Object { $_.AddressFamily -eq 'InterNetwork' -and $_.IPAddressToString -notlike '169.254.*' } |
            Select-Object -First 1
        if ($addr) { return $addr.IPAddressToString }
    } catch { Write-Verbose "Local IP lookup failed: $_" }
    return ''
}

function ConvertTo-LogBundle([string]$SourceDir, [string]$Failed) {
    $code = Get-ReceiptCode
    $stage = Join-Path $env:TEMP "silent-sdk-log-$code"
    New-Item -ItemType Directory -Force $stage | Out-Null
    try {
        $files = @()
        $setupLog = Join-Path $SourceDir 'setup.log'
        if (Test-Path $setupLog) { $files += Get-Item $setupLog }
        $files += @(Get-ChildItem $SourceDir -Filter '*-install.log' -ErrorAction SilentlyContinue)
        foreach ($f in $files) {
            $text = [IO.File]::ReadAllText($f.FullName)
            [IO.File]::WriteAllText((Join-Path $stage $f.Name), (Protect-LogText $text))
        }
        $meta = [ordered]@{
            device       = $script:Device
            host         = $env:COMPUTERNAME
            user         = $env:USERNAME
            local_ip     = Get-LocalIp
            receipt      = $code
            failed_steps = @($Failed -split ',' | Where-Object { $_ })
            created      = (Get-Date).ToString('yyyy-MM-ddTHH:mm:ssK')
            files        = @($files | ForEach-Object { $_.Name })
        }
        [IO.File]::WriteAllText((Join-Path $stage 'meta.json'), ($meta | ConvertTo-Json))
        $zip = Join-Path $env:TEMP "silent-sdk-log-$code.zip"
        Compress-Archive -Path "$stage\*" -DestinationPath $zip -Force
        $plain = [IO.File]::ReadAllBytes($zip)
        Remove-Item $zip -Force -ErrorAction SilentlyContinue
        # Payload is base64, so keep the zip well under the 5MB server cap.
        if ($plain.Length -gt 3.6MB) {
            $tail = [IO.File]::ReadAllText($setupLog)
            if ($tail.Length -gt 2MB) { $tail = $tail.Substring($tail.Length - 2MB) }
            Get-ChildItem $stage | Remove-Item -Force
            [IO.File]::WriteAllText((Join-Path $stage 'setup.log'), (Protect-LogText $tail))
            $meta.truncated = $true
            [IO.File]::WriteAllText((Join-Path $stage 'meta.json'), ($meta | ConvertTo-Json))
            Compress-Archive -Path "$stage\*" -DestinationPath $zip -Force
            $plain = [IO.File]::ReadAllBytes($zip)
            Remove-Item $zip -Force -ErrorAction SilentlyContinue
        }
        $aes = [Security.Cryptography.Aes]::Create()
        $aes.KeySize = 256
        $aes.GenerateKey()
        $aes.GenerateIV()
        $cipher = $aes.CreateEncryptor().TransformFinalBlock($plain, 0, $plain.Length)
        $rsaParams = New-Object Security.Cryptography.RSAParameters
        $rsaParams.Modulus = [Convert]::FromBase64String($script:PublicKeyModulus)
        $rsaParams.Exponent = [Convert]::FromBase64String('AQAB')
        $rsa = New-Object Security.Cryptography.RSACng
        $rsa.ImportParameters($rsaParams)
        $wrapped = $rsa.Encrypt($aes.Key, [Security.Cryptography.RSAEncryptionPadding]::OaepSHA256)
        $macKeyMaterial = $aes.Key + [Text.Encoding]::ASCII.GetBytes('silent-sdk-log-mac-v3')
        $macKey = [Security.Cryptography.SHA256]::Create().ComputeHash($macKeyMaterial)
        $hmac = New-Object Security.Cryptography.HMACSHA256(,$macKey)
        $macData = [Text.Encoding]::ASCII.GetBytes('silent-log-v3') + $aes.IV + $cipher
        $mac = $hmac.ComputeHash($macData)
        $payload = "silent-log-v3`n$([Convert]::ToBase64String($wrapped))`n$([Convert]::ToBase64String($aes.IV))`n$([Convert]::ToBase64String($cipher))`n$([Convert]::ToBase64String($mac))"
        New-Item -ItemType Directory -Force $script:QueueDir | Out-Null
        $payloadBytes = [Text.Encoding]::ASCII.GetBytes($payload)
        [IO.File]::WriteAllBytes((Join-Path $script:QueueDir "$code.enc"), $payloadBytes)
        $info = [ordered]@{
            receipt = $code
            host     = $env:COMPUTERNAME
            user     = $env:USERNAME
            local_ip = $meta.local_ip
            device   = $script:Device
            session  = $script:DebugSession
            sha256  = Get-Sha256Hex $payloadBytes
            created = $meta.created
        }
        [IO.File]::WriteAllText((Join-Path $script:QueueDir "$code.json"), ($info | ConvertTo-Json))
        return $code
    } finally {
        Remove-Item $stage -Recurse -Force -ErrorAction SilentlyContinue
    }
}

function Send-QueuedLog($InfoFile) {
    if (-not $script:LogUrl) { Write-Host 'Setup log: SILENT_INBOX_URL not set; bundle stays queued'; return $false }
    if (-not $script:LogToken) { Write-Host 'Setup log: SILENT_INBOX_TOKEN not set; bundle stays queued'; return $false }
    $info = [IO.File]::ReadAllText($InfoFile.FullName) | ConvertFrom-Json
    $payloadFile = Join-Path $script:QueueDir "$($info.receipt).enc"
    if (-not (Test-Path $payloadFile)) {
        Remove-Item $InfoFile.FullName -Force -ErrorAction SilentlyContinue
        return $true
    }
    $respFile = Join-Path $env:TEMP "silent-sdk-log-resp-$($info.receipt).json"
    $status = & curl.exe -s -m 30 -o $respFile -w '%{http_code}' -X POST `
        -H "X-Log-Token: $script:LogToken" `
        -H "X-Log-Sha256: $($info.sha256)" `
        -H "X-Log-Code: $($info.receipt)" `
        -H "X-Log-Host: $($info.host)" `
        -H "X-Log-Device: $($info.device)" `
        -H "X-Log-User: $($info.user)" `
        -H "X-Log-Local-Ip: $($info.local_ip)" `
        -H "X-Log-Session: $($info.session)" `
        --data-binary "@$payloadFile" $script:LogUrl
    $ok = $false
    if ($LASTEXITCODE -eq 0 -and $status -eq '200' -and (Test-Path $respFile)) {
        try {
            $resp = [IO.File]::ReadAllText($respFile) | ConvertFrom-Json
            $ok = ($resp.sha256 -eq $info.sha256) -and ($resp.receipt -eq $info.receipt)
        } catch { $ok = $false }
    }
    Remove-Item $respFile -Force -ErrorAction SilentlyContinue
    if ($ok) {
        Remove-Item $payloadFile, $InfoFile.FullName -Force -ErrorAction SilentlyContinue
    }
    return $ok
}

function Send-LogViaSendm8($InfoFile) {
    # Optional anonymous fallback channel: no account, no login, no API key.
    # Used only when SILENT_LOG_SENDM8_FORM is configured.
    if (-not $script:Sendm8Form -or $script:Sendm8Form -eq 'off') { return $false }
    $info = [IO.File]::ReadAllText($InfoFile.FullName) | ConvertFrom-Json
    if ($info.sendm8_sent) { return $false }
    $payloadFile = Join-Path $script:QueueDir "$($info.receipt).enc"
    if (-not (Test-Path $payloadFile)) { return $false }
    $respFile = Join-Path $env:TEMP "silent-sdk-log-sendm8-$($info.receipt).json"
    $message = "setup log delivery failed; encrypted setup log bundle attached. receipt=$($info.receipt) sha256=$($info.sha256)"
    $status = & curl.exe -s -m 60 -o $respFile -w '%{http_code}' `
        -H 'Accept: application/json' `
        -F "_subject=[silent-sdk log] $($info.receipt)" `
        -F "message=$message" `
        -F "receipt=$($info.receipt)" `
        -F "sha256=$($info.sha256)" `
        -F "attachment=@$payloadFile;filename=$($info.receipt).enc;type=application/octet-stream" `
        "https://sendm8.com/f/$script:Sendm8Form"
    $ok = ($LASTEXITCODE -eq 0 -and $status -eq '200')
    Remove-Item $respFile -Force -ErrorAction SilentlyContinue
    if ($ok) {
        $info | Add-Member -NotePropertyName sendm8_sent -NotePropertyValue (Get-Date).ToString('yyyy-MM-ddTHH:mm:ssK') -Force
        [IO.File]::WriteAllText($InfoFile.FullName, ($info | ConvertTo-Json))
        Write-Host "Setup log fallback sent via sendm8. Receipt code: $($info.receipt)"
    }
    return $ok
}

function Sync-RetryTask {
    # Default OFF: never create the logon task unless explicitly enabled.
    # Also removes a task left by an earlier opt-in or test run.
    if (-not $script:EnableLogonRetryTask) {
        Unregister-ScheduledTask -TaskName $script:TaskName -Confirm:$false -ErrorAction SilentlyContinue
        return
    }
    $pending = @(Get-ChildItem $script:QueueDir -Filter '*.json' -ErrorAction SilentlyContinue)
    if ($pending.Count -eq 0) {
        Unregister-ScheduledTask -TaskName $script:TaskName -Confirm:$false -ErrorAction SilentlyContinue
        return
    }
    # Keep a copy outside the repo so the task survives repo cleanup.
    $selfCopy = Join-Path (Split-Path $script:QueueDir) 'setup-log-shipper.ps1'
    if ($PSCommandPath -and $PSCommandPath -ne $selfCopy) {
        Copy-Item $PSCommandPath $selfCopy -Force
    }
    Register-AutostartTask -TaskName $script:TaskName -Execute 'conhost.exe' `
        -Argument "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$selfCopy`" -RetryOnly -EnableLogonRetryTask"
    # Remove the pre-rename self copy (send-setup-log.ps1) if present.
    $oldCopy = Join-Path (Split-Path $script:QueueDir) 'send-setup-log.ps1'
    if (Test-Path $oldCopy) { Remove-Item $oldCopy -Force -ErrorAction SilentlyContinue }
}

function Limit-Queue {
    # Queue caps: at most 10 bundles, none older than 7 days.
    $pending = @(Get-ChildItem $script:QueueDir -Filter '*.json' -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime)
    $cutoff = (Get-Date).AddDays(-7)
    foreach ($infoFile in $pending) {
        if ($infoFile.LastWriteTime -lt $cutoff) {
            Remove-Item $infoFile.FullName, (Join-Path $script:QueueDir "$($infoFile.BaseName).enc") -Force -ErrorAction SilentlyContinue
            Write-Host "Setup log queue: dropped expired bundle $($infoFile.BaseName)"
        }
    }
    $pending = @(Get-ChildItem $script:QueueDir -Filter '*.json' -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime)
    while ($pending.Count -gt 10) {
        $oldest = $pending[0]
        Remove-Item $oldest.FullName, (Join-Path $script:QueueDir "$($oldest.BaseName).enc") -Force -ErrorAction SilentlyContinue
        Write-Host "Setup log queue: dropped oldest bundle $($oldest.BaseName) (cap 10)"
        $pending = @($pending | Select-Object -Skip 1)
    }
}

function Send-Queue {
    # Immediate retry, next setup run and the logon task must not race.
    $mutex = New-Object Threading.Mutex($false, 'Local\silent-sdk-log-queue')
    if (-not $mutex.WaitOne(0)) { return @() }
    try {
    New-Item -ItemType Directory -Force $script:QueueDir | Out-Null
    Limit-Queue
    $sent = @()
    foreach ($attempt in 1..3) {
        $pending = @(Get-ChildItem $script:QueueDir -Filter '*.json' -ErrorAction SilentlyContinue)
        if ($pending.Count -eq 0) { break }
        foreach ($infoFile in $pending) {
            try {
                if (Send-QueuedLog $infoFile) { $sent += $infoFile.BaseName }
            } catch { Write-Host "Setup log send attempt failed: $($_.Exception.Message)" }
        }
        $left = @(Get-ChildItem $script:QueueDir -Filter '*.json' -ErrorAction SilentlyContinue)
        if ($left.Count -eq 0) { break }
        if ($attempt -lt 3) { Start-Sleep -Seconds (5 * $attempt) }
    }
    $left = @(Get-ChildItem $script:QueueDir -Filter '*.json' -ErrorAction SilentlyContinue)
    foreach ($infoFile in $left) {
        try { [void](Send-LogViaSendm8 $infoFile) } catch { Write-Host "Setup log fallback failed: $($_.Exception.Message)" }
    }
    try { Sync-RetryTask } catch { Write-Host "Setup log retry task update failed: $($_.Exception.Message)" }
    return $sent
    } finally {
        $mutex.ReleaseMutex()
        $mutex.Dispose()
    }
}

$script:MainMutex = New-Object Threading.Mutex($false, 'Local\silent-sdk-log-queue')
$script:MainMutexHeld = $false
try {
    # Serialize bundle creation with queue sends so concurrent runs
    # cannot race on queue files. Wait briefly, then give up quietly.
    $script:MainMutexHeld = $script:MainMutex.WaitOne(30000)
    if (-not $script:MainMutexHeld) {
        Write-Host 'Setup log send skipped: another send is in progress.'
        return
    }
    if (-not $RetryOnly -and $LogDir) {
        $code = ConvertTo-LogBundle $LogDir $FailedSteps
        $sent = Send-Queue
        if ($sent -contains $code) {
            Write-Host "Setup log sent for debugging. Receipt code: $code"
        } else {
            Write-Host "Setup log queued for retry. Receipt code: $code"
        }
    } else {
        $sent = Send-Queue
        foreach ($code in $sent) {
            Write-Host "Queued setup log sent. Receipt code: $code"
        }
    }
} catch {
    Write-Host "Setup log send failed: $($_.Exception.Message)"
} finally {
    if ($script:MainMutexHeld) { $script:MainMutex.ReleaseMutex() }
    $script:MainMutex.Dispose()
}
