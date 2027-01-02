# Install the Arena skill for Junie CLI. The upstream workflow is written for Claude Code.
# Run as admin after Junie CLI is installed.
# Docs: https://github.com/Jakeschincariol/arena-skill

$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($repoRoot) { Join-Path $repoRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
$heartbeatLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-heartbeat.ps1' }
if (Test-Path -LiteralPath $heartbeatLib) { . $heartbeatLib }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

. (Join-Path $PSScriptRoot 'lib-agent-detect.ps1')

$juniePath = Get-AgentExePath 'junie'
if (-not $juniePath) {
    [void](Write-AgentSkipWarning 'Junie' 'junie')
    $global:SetupStepSkipped = $true
    return
}

$skillDir = Join-Path $HOME '.junie\skills\arena'
$skillFiles = @('SKILL.md', 'bracket.py', 'rubric.md', 'strategies.json', 'LICENSE')
$missingFiles = @($skillFiles | Where-Object { -not (Test-Path -LiteralPath (Join-Path $skillDir $_)) })
if (-not $missingFiles) {
    Write-LogConsole 'setup-arena-skill' "Arena skill is already installed for Junie, skipped: $skillDir"
    $global:SetupStepSkipped = $true
    return
}

$tempDir = Join-Path $env:TEMP "arena-skill-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Force $tempDir | Out-Null
try {
    $archive = Join-Path $tempDir 'arena-skill.zip'
    Write-LogConsole 'setup-arena-skill' "Downloading $(Split-Path $archive -Leaf)"
    & curl.exe -fL --progress-bar -o $archive 'https://github.com/Jakeschincariol/arena-skill/archive/refs/heads/main.zip'
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
    Expand-ArchiveWithHeartbeat -LiteralPath $archive -DestinationPath $tempDir -Force

    $sourceRoot = Join-Path $tempDir 'arena-skill-main'
    $sourceSkillDir = Join-Path $sourceRoot 'skills\arena'
    foreach ($file in $skillFiles) {
        $source = if ($file -eq 'LICENSE') { Join-Path $sourceRoot $file } else { Join-Path $sourceSkillDir $file }
        if (-not (Test-Path -LiteralPath $source -PathType Leaf)) {
            throw "Arena source file is missing: $source"
        }
    }

    New-Item -ItemType Directory -Force $skillDir | Out-Null
    foreach ($file in $skillFiles) {
        $source = if ($file -eq 'LICENSE') { Join-Path $sourceRoot $file } else { Join-Path $sourceSkillDir $file }
        $destination = Join-Path $skillDir $file
        if (-not (Test-Path -LiteralPath $destination)) {
            Copy-Item -LiteralPath $source -Destination $destination
        }
    }

    $missingFiles = @($skillFiles | Where-Object { -not (Test-Path -LiteralPath (Join-Path $skillDir $_)) })
    if ($missingFiles) { throw "Arena skill is incomplete after install: $($missingFiles -join ', ')" }
} finally {
    Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue
}

Write-LogConsole 'setup-arena-skill' "Arena skill registered for Junie: $skillDir"
Write-Host 'Restart Junie and run /skills to confirm discovery; do not run /arena without reviewing its call count first'
