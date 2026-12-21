# CI PSScriptAnalyzer 검사를 커밋 전에 같은 기준으로 돌린다.
# 인자: 검사할 .ps1 파일 경로들 (저장소 루트 기준 상대 경로)
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Files)

$ErrorActionPreference = 'Stop'
if (-not $Files -or $Files.Count -eq 0) { exit 0 }

$module = Get-Module -ListAvailable PSScriptAnalyzer |
    Where-Object { $_.Version -eq [version]'1.25.0' } | Select-Object -First 1
if (-not $module) {
    Write-Host 'PSScriptAnalyzer 1.25.0 not installed. Run once in PowerShell:'
    Write-Host '  Install-Module PSScriptAnalyzer -RequiredVersion 1.25.0 -Scope CurrentUser -Force -SkipPublisherCheck'
    exit 1
}
Import-Module PSScriptAnalyzer -RequiredVersion 1.25.0

$settings = '.github/static-checks/PSScriptAnalyzerSettings.psd1'
$baseline = @{}
Get-Content '.github/static-checks/psscriptanalyzer-baseline.txt' | ForEach-Object {
    if ($_.Trim()) { $baseline[$_.Trim()] = $true }
}

$new = @()
foreach ($file in $Files) {
    $results = Invoke-ScriptAnalyzer -Path $file -Settings $settings
    foreach ($r in $results) {
        $fingerprint = "$file|$($r.RuleName)|$($r.Message)"
        if (-not $baseline.ContainsKey($fingerprint)) {
            $new += "new PSScriptAnalyzer warning: $file line $($r.Line) $($r.RuleName): $($r.Message)"
        }
    }
}
if ($new.Count -gt 0) {
    $new | ForEach-Object { Write-Host $_ }
    exit 1
}
exit 0
