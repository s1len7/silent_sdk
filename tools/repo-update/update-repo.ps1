# silent-log-exception: interactive console updater, output is the UI
# Safe repository updater for silent_sdk (ASCII-only, UTF-8 BOM + CRLF).
# Performs git fetch + --ff-only pull; offers interactive options if merge is needed.
param(
    [string]$Remote = 'origin',
    [string]$Branch = 'main',
    [string]$RepoRoot = ''
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
if ($RepoRoot -and (Test-Path -LiteralPath $RepoRoot)) {
    $repoRoot = (Resolve-Path -LiteralPath $RepoRoot).Path
} else {
    $repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
}
Set-Location -LiteralPath $repoRoot
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')

Write-LogConsole 'repo-update' "Repo: $repoRoot"
Write-LogConsole 'repo-update' "Fetching $Remote/$Branch ..."
& git fetch $Remote $Branch
if ($LASTEXITCODE -ne 0) {
    Write-LogConsole 'repo-update' 'git fetch failed. Check network or credentials.'
    exit 1
}

$localHead = (& git rev-parse HEAD).Trim()
$remoteHead = (& git rev-parse "$Remote/$Branch").Trim()
if ($localHead -eq $remoteHead) {
    Write-LogConsole 'repo-update' "Already up to date ($($localHead.Substring(0, 7)))."
    exit 0
}

Write-LogConsole 'repo-update' "Attempting safe fast-forward pull ..."
& git pull --ff-only $Remote $Branch
if ($LASTEXITCODE -eq 0) {
    $newHead = (& git rev-parse --short HEAD).Trim()
    Write-LogConsole 'repo-update' "Updated cleanly to $newHead."
    exit 0
}

$trackedDirty = (& git status --porcelain --untracked-files=no)
if (-not $trackedDirty) {
    Write-LogConsole 'repo-update' "Trying safe automatic rebase (no tracked local edits) ..."
    & git pull --rebase $Remote $Branch
    if ($LASTEXITCODE -eq 0) {
        $newHead = (& git rev-parse --short HEAD).Trim()
        Write-LogConsole 'repo-update' "Rebased cleanly onto $Remote/$Branch ($newHead)."
        exit 0
    }
    Write-LogConsole 'repo-update' "Automatic rebase hit a conflict; aborting safely ..."
    & git rebase --abort | Out-Null
}

Write-Host ''
Write-LogConsole 'repo-update' 'Fast-forward was not possible (local changes or diverged history).'
Write-Host 'Modified / untracked files:' -ForegroundColor Cyan
& git status --short
Write-Host ''
Write-Host 'Choose next action:'
Write-Host '  [1] Auto-stash -> pull --ff-only -> stash pop'
Write-Host '  [2] Delegate merge to local AI agent (junie / claude / cline)'
Write-Host '  [3] Show diff summary and stop safely'
Write-Host '  [4] Exit without changes'
$choice = Read-Host 'Select [1-4]'

switch ($choice.Trim()) {
    '1' {
        $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
        Write-LogConsole 'repo-update' "Stashing local changes (update-repo-$stamp) ..."
        & git stash push -u -m "update-repo-$stamp"
        if ($LASTEXITCODE -ne 0) { exit 1 }
        & git pull --ff-only $Remote $Branch
        if ($LASTEXITCODE -ne 0) {
            Write-LogConsole 'repo-update' 'pull --ff-only still failed. Changes remain safely in git stash.'
            exit 1
        }
        Write-LogConsole 'repo-update' 'Restoring stashed changes ...'
        & git stash pop
        if ($LASTEXITCODE -ne 0) {
            Write-LogConsole 'repo-update' 'Merge conflict during stash pop. Resolve conflicts manually or rerun and choose [2].'
            exit 1
        }
        Write-LogConsole 'repo-update' 'Updated and local changes reapplied.'
    }
    '2' {
        $agent = $null
        foreach ($candidate in @('junie', 'claude', 'cline')) {
            if (Get-Command $candidate -ErrorAction SilentlyContinue) {
                $agent = $candidate
                break
            }
        }
        if (-not $agent) {
            Write-LogConsole 'repo-update' 'No local agent CLI found (checked: junie, claude, cline).'
            exit 1
        }
        $prompt = "Safely sync this repository with $Remote/$Branch while preserving local edits. Inspect git status and git log --oneline -5 before changing anything. Do not force-push or discard local work."
        Write-LogConsole 'repo-update' "Handing off to '$agent' ..."
        if ($agent -eq 'junie') {
            & junie -p $prompt
        } elseif ($agent -eq 'claude') {
            & claude -p $prompt
        } else {
            & cline $prompt
        }
    }
    '3' {
        Write-LogConsole 'repo-update' "Commits on $Remote/$Branch not in HEAD:"
        & git --no-pager log --oneline "HEAD..$Remote/$Branch"
        Write-LogConsole 'repo-update' "Local commits not on ${Remote}/${Branch}:"
        & git --no-pager log --oneline "$Remote/${Branch}..HEAD"
    }
    default {
        Write-LogConsole 'repo-update' 'Cancelled. No changes made.'
    }
}
