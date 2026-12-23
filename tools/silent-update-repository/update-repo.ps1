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

Write-Host "[silent_sdk][update-repository] Repo: $repoRoot"
Write-Host "[silent_sdk][update-repository] Fetching $Remote/$Branch ..."
& git fetch $Remote $Branch
if ($LASTEXITCODE -ne 0) {
    Write-Host '[silent_sdk][update-repository] git fetch failed. Check network or credentials.' -ForegroundColor Red
    exit 1
}

$localHead = (& git rev-parse HEAD).Trim()
$remoteHead = (& git rev-parse "$Remote/$Branch").Trim()
if ($localHead -eq $remoteHead) {
    Write-Host "[silent_sdk][update-repository] Already up to date ($($localHead.Substring(0, 7)))." -ForegroundColor Green
    exit 0
}

Write-Host "[silent_sdk][update-repository] Attempting safe fast-forward pull ..."
& git pull --ff-only $Remote $Branch
if ($LASTEXITCODE -eq 0) {
    $newHead = (& git rev-parse --short HEAD).Trim()
    Write-Host "[silent_sdk][update-repository] Updated cleanly to $newHead." -ForegroundColor Green
    exit 0
}

$trackedDirty = (& git status --porcelain --untracked-files=no)
if (-not $trackedDirty) {
    Write-Host "[silent_sdk][update-repository] Trying safe automatic rebase (no tracked local edits) ..." -ForegroundColor Cyan
    & git pull --rebase $Remote $Branch
    if ($LASTEXITCODE -eq 0) {
        $newHead = (& git rev-parse --short HEAD).Trim()
        Write-Host "[silent_sdk][update-repository] Rebased cleanly onto $Remote/$Branch ($newHead)." -ForegroundColor Green
        exit 0
    }
    Write-Host "[silent_sdk][update-repository] Automatic rebase hit a conflict; aborting safely ..." -ForegroundColor Yellow
    & git rebase --abort | Out-Null
}

Write-Host ''
Write-Host '[silent_sdk][update-repository] Fast-forward was not possible (local changes or diverged history).' -ForegroundColor Yellow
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
        Write-Host "[silent_sdk][update-repository] Stashing local changes (update-repo-$stamp) ..."
        & git stash push -u -m "update-repo-$stamp"
        if ($LASTEXITCODE -ne 0) { exit 1 }
        & git pull --ff-only $Remote $Branch
        if ($LASTEXITCODE -ne 0) {
            Write-Host '[silent_sdk][update-repository] pull --ff-only still failed. Changes remain safely in git stash.' -ForegroundColor Red
            exit 1
        }
        Write-Host '[silent_sdk][update-repository] Restoring stashed changes ...'
        & git stash pop
        if ($LASTEXITCODE -ne 0) {
            Write-Host '[silent_sdk][update-repository] Merge conflict during stash pop. Resolve conflicts manually or rerun and choose [2].' -ForegroundColor Yellow
            exit 1
        }
        Write-Host '[silent_sdk][update-repository] Updated and local changes reapplied.' -ForegroundColor Green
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
            Write-Host '[silent_sdk][update-repository] No local agent CLI found (checked: junie, claude, cline).' -ForegroundColor Red
            exit 1
        }
        $prompt = "Safely sync this repository with $Remote/$Branch while preserving local edits. Inspect git status and git log --oneline -5 before changing anything. Do not force-push or discard local work."
        Write-Host "[silent_sdk][update-repository] Handing off to '$agent' ..." -ForegroundColor Cyan
        if ($agent -eq 'junie') {
            & junie -p $prompt
        } elseif ($agent -eq 'claude') {
            & claude -p $prompt
        } else {
            & cline $prompt
        }
    }
    '3' {
        Write-Host "[silent_sdk][update-repository] Commits on $Remote/$Branch not in HEAD:" -ForegroundColor Cyan
        & git --no-pager log --oneline "HEAD..$Remote/$Branch"
        Write-Host "[silent_sdk][update-repository] Local commits not on ${Remote}/${Branch}:" -ForegroundColor Cyan
        & git --no-pager log --oneline "$Remote/${Branch}..HEAD"
    }
    default {
        Write-Host '[silent_sdk][update-repository] Cancelled. No changes made.'
    }
}
