# incompetech 공개 배경음악(CC BY 4.0)을 공식 사이트에서 내려받는다.
# 사용법: .\download.ps1 [-Force]
#   -Force  이미 받은 파일도 다시 내려받는다.
# 이미 받은 파일은 건너뛰고, 임시 파일에 받은 뒤 성공했을 때만 제자리로 옮긴다.
[CmdletBinding()]
param(
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Path $MyInvocation.MyCommand.Path -Parent }

$tracks = @(
    @{ Name = 'kevin-macleod-carefree.mp3'; Url = 'https://incompetech.com/music/royalty-free/mp3-royaltyfree/Carefree.mp3' }
    @{ Name = 'kevin-macleod-monkeys-spinning-monkeys.mp3'; Url = 'https://incompetech.com/music/royalty-free/mp3-royaltyfree/Monkeys%20Spinning%20Monkeys.mp3' }
)

$failed = $false
foreach ($track in $tracks) {
    $dest = Join-Path -Path $scriptDir -ChildPath $track.Name
    if ((Test-Path -LiteralPath $dest) -and -not $Force) {
        Write-Host "skip (already exists): $($track.Name)"
        continue
    }
    $tmp = "$dest.part.$PID"
    Write-Host "download: $($track.Name)"
    try {
        Invoke-WebRequest -Uri $track.Url -OutFile $tmp -UseBasicParsing
        Move-Item -LiteralPath $tmp -Destination $dest -Force
        Write-Host "saved: $($track.Name)"
    } catch {
        if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force }
        Write-Warning "failed: $($track.Name) ($($track.Url)): $($_.Exception.Message)"
        $failed = $true
    }
}

if ($failed) { exit 1 }
