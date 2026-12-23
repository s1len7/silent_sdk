# Claude Code 전역 설정(`~/.claude`)을 silent_sdk 기준으로 연결한다.
# - `~/.claude/CLAUDE.md`에 `@<silent_sdk>/AGENTS.md` (슬래시 `/`, 공백 이스케이프) 한 줄을 추가
# - `silent_sdk/.claude/{skills,commands,agents}` 중 존재하는 폴더를 Windows 정션(Junction)으로 연결
# - 개인 키·로그인 캐시·대화 기록이 섞이는 `~/.claude/settings.json` 및 `.claude.json`은 건드리지 않음
# 문서: https://code.claude.com/docs/en/memory

$ErrorActionPreference = 'Stop'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$claudeHome = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $env:USERPROFILE '.claude' }
$sdkClaudeDir = Join-Path $repoRoot '.claude'
$agentsMd = Join-Path $repoRoot 'AGENTS.md'

if (-not (Test-Path -LiteralPath $agentsMd)) {
    throw "AGENTS.md not found: $agentsMd"
}

New-Item -ItemType Directory -Force -Path $claudeHome | Out-Null

$changed = $false
$timestamp = Get-Date -Format 'yyyyMMdd-HHmmss'

# 1. `~/.claude/CLAUDE.md` -> `@<silent_sdk>/AGENTS.md` import
$claudeMdPath = Join-Path $claudeHome 'CLAUDE.md'
$normalizedAgents = ($agentsMd -replace '\\', '/') -replace ' ', '\ '
$importLine = "@$normalizedAgents"

$existingMd = ''
if (Test-Path -LiteralPath $claudeMdPath) {
    $existingMd = [System.IO.File]::ReadAllText($claudeMdPath, [System.Text.Encoding]::UTF8)
}

if ($existingMd -match [regex]::Escape($importLine)) {
    Write-Host "SKIP: CLAUDE.md already imports $importLine"
} else {
    $newMd = if ([string]::IsNullOrWhiteSpace($existingMd)) {
        "# Global instructions`r`n`r`n$importLine`r`n"
    } else {
        ($existingMd.TrimEnd()) + "`r`n`r`n$importLine`r`n"
    }
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($claudeMdPath, $newMd, $utf8NoBom)
    Write-Host "UPDATED: Added $importLine to $claudeMdPath"
    $changed = $true
}

# 2. `~/.claude/{skills,commands,agents}` -> `silent_sdk/.claude/...` Junction
$linkTargets = @('skills', 'commands', 'agents')
foreach ($name in $linkTargets) {
    $sourceDir = Join-Path $sdkClaudeDir $name
    $destPath = Join-Path $claudeHome $name

    if (-not (Test-Path -LiteralPath $sourceDir)) {
        Write-Host "SKIP: $sourceDir does not exist yet"
        continue
    }

    $resolvedSource = (Resolve-Path -LiteralPath $sourceDir).Path.TrimEnd('\')
    if (Test-Path -LiteralPath $destPath) {
        $item = Get-Item -LiteralPath $destPath -Force
        if ($item.LinkType -eq 'Junction' -or $item.LinkType -eq 'SymbolicLink') {
            $currentTarget = [string]($item.Target | Select-Object -First 1)
            $currentTarget = $currentTarget.TrimEnd('\')
            if ($currentTarget -ieq $resolvedSource) {
                Write-Host "SKIP: $destPath already linked to $resolvedSource"
                continue
            }
            $backupPath = "${destPath}.bak-${timestamp}"
            Move-Item -LiteralPath $destPath -Destination $backupPath
            Write-Host "BACKUP: Existing link moved to $backupPath"
        } else {
            $backupPath = "${destPath}.bak-${timestamp}"
            Move-Item -LiteralPath $destPath -Destination $backupPath
            Write-Host "BACKUP: Existing directory moved to $backupPath"
        }
    }

    New-Item -ItemType Junction -Path $destPath -Target $resolvedSource | Out-Null
    Write-Host "LINKED: $destPath -> $resolvedSource"
    $changed = $true
}

if (-not $changed) {
    $global:SetupStepSkipped = $true
    Write-Host 'All Claude Code links are already up to date (SKIP).'
} else {
    Write-Host 'Claude Code configuration linked successfully.'
}
