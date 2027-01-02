# Setup Git for Windows (64-bit) from the official GitHub releases, then
# set the global commit identity and defaults.
#
# -Edition Full (default): the full Git for Windows distribution including
# Git Bash (bin\bash.exe), installed per-user from the official PortableGit
# self-extracting archive. Claude Code and other agent hooks run bash
# scripts and fail without Git Bash, so machines that run agents need Full.
# -Edition MinGit: the official minimal MinGit zip. Core git commands only
# (clone, pull, push, stash), no Git Bash, GUI or credential manager; much
# smaller, for lite/borrowed-PC setups that only need git itself.
#
# Always per-user (%LOCALAPPDATA%\Programs\Git, no admin needed), even in
# elevated sessions, so borrowed PCs stay clean. An existing install that
# satisfies the requested edition is kept as is (Full also satisfies a
# MinGit request; it is never downgraded). A MinGit-only install does not
# satisfy -Edition Full: Full is installed over it instead of skipping.
# Shared by desktop (Full), generic-windows (lite: MinGit, standard and
# complete: Full) and thinkpad-s2-2g (default Full).
param(
    [ValidateSet('Full', 'MinGit')]
    [string]$Edition = 'Full'
)

$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

# silent-log: status lines go through Write-LogConsole; fall back to plain
# Write-Host output when the helper is not available (standalone copy).
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLog = if ($repoRoot) { Join-Path $repoRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLog -and (Test-Path -LiteralPath $silentLog)) { . $silentLog }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
    Remove-Variable silentLog -ErrorAction SilentlyContinue
}


$ErrorActionPreference = 'Stop'
$pathVerifyLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-path-verify.ps1' }
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-git' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$isElevated = (New-Object Security.Principal.WindowsPrincipal($identity)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'

# Remove Explorer context menu entries (Git GUI / Git Bash Here)
foreach ($k in 'Registry::HKEY_CLASSES_ROOT\Directory\shell\git_gui','Registry::HKEY_CLASSES_ROOT\Directory\shell\git_shell','Registry::HKEY_CLASSES_ROOT\Directory\Background\shell\git_gui','Registry::HKEY_CLASSES_ROOT\Directory\Background\shell\git_shell') {
    if (Test-Path $k) { Remove-Item $k -Recurse -Force -ErrorAction SilentlyContinue; Write-LogConsole 'setup-git' "Removed Explorer menu: $k" }
}
Write-LogConsole 'setup-git' "Environment: $($os.ProductName) build $($os.CurrentBuild), admin session: $isElevated, install scope: per-user, edition: $Edition"

# Global settings (~/.gitconfig of this Windows account only):
# commit identity with the GitHub noreply address so the real email never lands in commits,
# 'main' as the first branch of new repos (GitHub default), remote-deleted branches pruned on fetch,
# and pull rebasing with autostash so VS Code Pull/Sync stays linear and handles uncommitted edits cleanly
$gitConfig = [ordered]@{
    'user.name'          = 'silent'
    'user.email'         = '20176737+s1len7@users.noreply.github.com'
    'init.defaultBranch' = 'main'
    'fetch.prune'        = 'true'
    'pull.rebase'        = 'true'
    'rebase.autoStash'   = 'true'
}
$installDir = "$env:LOCALAPPDATA\Programs\Git"
$userGit  = "$installDir\cmd\git.exe"
$machineGit = "$env:ProgramFiles\Git\cmd\git.exe"

# Existing Git wins (any install), so a machine-wide Git is not reinstalled for the user
$git = @($userGit, $machineGit) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $git) {
    $command = Get-Command git -ErrorAction SilentlyContinue
    if ($command) { $git = $command.Source }
}

# Which edition an existing git.exe belongs to: Full ships bin\bash.exe
# next to cmd\git.exe, MinGit does not.
function Get-GitEdition {
    param([string]$GitExe)
    if (-not $GitExe) { return $null }
    $root = Split-Path (Split-Path $GitExe)
    if (Test-Path (Join-Path $root 'bin\bash.exe')) { 'Full' } else { 'MinGit' }
}
$existingEdition = Get-GitEdition $git
# Full is a superset of MinGit, so it satisfies either request and is
# never downgraded. MinGit satisfies only a MinGit request.
$editionSatisfied = ($existingEdition -eq 'Full') -or ($existingEdition -eq $Edition)
if ($git) { Write-LogConsole 'setup-git' "Existing Git: $git ($existingEdition), requested edition: $Edition" }

# Global settings are checked separately from the install: each of the
# configured settings is read back, and only missing or differing ones are set.
function Get-PendingConfig {
    @($gitConfig.Keys | Where-Object { (& $git config --global $_) -ne $gitConfig[$_] })
}

function Set-GlobalConfig {
    [CmdletBinding(SupportsShouldProcess)]
    param()
    $pending = Get-PendingConfig
    if (-not $pending) {
        Write-LogConsole 'setup-git' 'Git global settings already set, nothing to apply'
        return
    }
    if (-not $PSCmdlet.ShouldProcess('git global config', 'Apply pending settings')) { return }
    foreach ($key in $pending) {
        & $git config --global $key $gitConfig[$key]
        if ($LASTEXITCODE -ne 0) { throw "git config $key failed: exit code $LASTEXITCODE" }
        Write-LogConsole 'setup-git' "Git global setting $key = $($gitConfig[$key])"
    }
    Write-LogConsole 'setup-git' 'Git global settings are set'
}

function Test-GitOnPath {
    param([string]$CmdDir)
    @('Machine', 'User') | Where-Object {
        ([Environment]::GetEnvironmentVariable('Path', $_) -split ';' |
            ForEach-Object { $_.Trim().TrimEnd('\') }) -contains $CmdDir.TrimEnd('\')
    }
}

function Add-GitToPath {
    param([string]$CmdDir)
    # Machine PATH needs elevation; without it, fall back to the user PATH
    # so git works in new terminals of this account.
    $scopes = if ($CmdDir -like "$env:ProgramFiles*" -and $isElevated) { @('Machine') } else { @('User') }
    foreach ($scope in $scopes) {
        try {
            $path = [Environment]::GetEnvironmentVariable('Path', $scope)
            if ($path -and -not $path.EndsWith(';')) { $path = "$path;" }
            [Environment]::SetEnvironmentVariable('Path', "$path$CmdDir", $scope)
            Test-FreshCommandPath 'git'
            Write-LogConsole 'setup-git' "Added $CmdDir to the $scope PATH (open a new terminal to use git)"
            return
        } catch {
            Write-Warning "$CmdDir could not be added to the $scope PATH: $($_.Exception.Message)"
        }
    }
    throw "Git is installed but $CmdDir could not be added to PATH"
}

# Already installed in the requested edition and every setting is in place:
# Git updates are left to the user. The file alone is not enough to skip;
# the edition must satisfy the request and cmd must be on PATH as well.
if ($git -and $editionSatisfied -and -not (Get-PendingConfig)) {
    $cmdDir = Split-Path $git
    if (Test-GitOnPath $cmdDir) {
        Write-LogConsole 'setup-git' "Git ($existingEdition) is already installed with the global settings and on PATH, skipped: $($gitConfig.Keys -join ', ')"
        $global:SetupStepSkipped = $true
        return
    }
    Add-GitToPath $cmdDir
    return
}

if ($git -and $editionSatisfied) {
    Write-LogConsole 'setup-git' 'Git is already installed, only setting the global settings'
} else {
    if ($git) {
        Write-LogConsole 'setup-git' "Existing Git is $existingEdition but $Edition was requested, installing $Edition instead of skipping"
    }
    $release = Invoke-RestMethod https://api.github.com/repos/git-for-windows/git/releases/latest -UseBasicParsing -TimeoutSec 30
    $pattern = if ($Edition -eq 'Full') { '^PortableGit-[\d.]+-64-bit\.7z\.exe$' } else { '^MinGit-[\d.]+-64-bit\.zip$' }
    $asset = $release.assets | Where-Object name -match $pattern | Select-Object -First 1
    if (-not $asset) { throw "$Edition asset not found in release $($release.tag_name)" }
    $file = "$env:TEMP\$($asset.name)"
    Write-LogConsole 'setup-git' "Downloading $($asset.name)"
    & curl.exe -fL --progress-bar -o $file $asset.browser_download_url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
    if (-not (Test-Path $installDir)) { New-Item -ItemType Directory -Path $installDir -Force | Out-Null }
    if ($Edition -eq 'Full') {
        # PortableGit is a self-extracting 7z archive; -y extracts silently
        # and -o<dir> sets the target (no space after -o).
        $proc = Start-Process -FilePath $file -ArgumentList @('-y', "-o$installDir") -Wait -PassThru -NoNewWindow
        if ($proc.ExitCode -ne 0) { throw "PortableGit extract failed: exit code $($proc.ExitCode)" }
    } else {
        Expand-Archive -Path $file -DestinationPath $installDir -Force
    }
    $git = $userGit
    if (-not (Test-Path $git)) { throw "Git not found after install: $git" }
    $installedEdition = Get-GitEdition $git
    if ($installedEdition -ne $Edition) { throw "Installed Git edition is $installedEdition, expected $Edition ($git)" }
    if (-not (Test-GitOnPath (Split-Path $git))) { Add-GitToPath (Split-Path $git) }
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
    Write-LogConsole 'setup-git' "Git $Edition $($release.tag_name) setup done: $(& $git --version)"
}

# Global config goes to this account's home
Set-GlobalConfig
