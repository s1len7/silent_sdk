[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $env:RELAY_TOKEN) {
    $oarConfig = Join-Path (Split-Path -Parent $here) 'config.json'
    if (Test-Path -LiteralPath $oarConfig) {
        $oarRaw = Get-Content -LiteralPath $oarConfig -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($oarRaw.token) { $env:RELAY_TOKEN = [string]$oarRaw.token }
    }
}
& py -3 (Join-Path $here 'bridge.py') >> (Join-Path $here 'bridge.log') 2>&1
