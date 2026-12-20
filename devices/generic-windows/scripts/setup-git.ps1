# Setup the latest Git for Windows (64-bit) from GitHub releases, then set the global commit identity and defaults.
# Elevated sessions get the machine-wide install; unelevated sessions get the
# per-user install (%LOCALAPPDATA%\Programs\Git, no admin needed), so borrowed
# PCs without admin rights still work. Shared by desktop, generic-windows,
# thinkpad-s2-2g and titan-s260 (Windows 10/11).

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# Installer logs go to the setup log folder (TEMP when run alone)
$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$isElevated = (New-Object Security.Principal.WindowsPrincipal($identity)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$UserScope = $true  # always per-user, even when elevated
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'

# Remove Explorer context menu entries (Git GUI / Git Bash Here)
foreach ($k in 'Registry::HKEY_CLASSES_ROOT\Directory\shell\git_gui','Registry::HKEY_CLASSES_ROOT\Directory\shell\git_shell','Registry::HKEY_CLASSES_ROOT\Directory\Background\shell\git_gui','Registry::HKEY_CLASSES_ROOT\Directory\Background\shell\git_shell') {
    if (Test-Path $k) { Remove-Item $k -Recurse -Force -ErrorAction SilentlyContinue; Write-Host "Removed Explorer menu: $k" }
}
Write-Host "Environment: $($os.ProductName) build $($os.CurrentBuild), admin session: $isElevated, install scope: $(if ($UserScope) { 'per-user' } else { 'machine-wide' })"

# Global settings (~/.gitconfig of this Windows account only):
# commit identity with the GitHub noreply address so the real email never lands in commits,
# 'main' as the first branch of new repos (GitHub default), remote-deleted branches pruned on fetch,
# and pull merging instead of rebasing (AGENTS.md: pull, or fetch then merge; Ubuntu has no default for it)
$gitConfig = [ordered]@{
    'user.name'          = 'silent'
    'user.email'         = '20176737+s1len7@users.noreply.github.com'
    'init.defaultBranch' = 'main'
    'fetch.prune'        = 'true'
    'pull.rebase'        = 'false'
}
$userGit  = "$env:LOCALAPPDATA\Programs\Git\cmd\git.exe"
$machineGit = "$env:ProgramFiles\Git\cmd\git.exe"

# Existing Git wins (any install), so a machine-wide Git is not reinstalled for the user
$git = @($userGit, $machineGit) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $git) {
    $command = Get-Command git -ErrorAction SilentlyContinue
    if ($command) { $git = $command.Source }
}

# Global settings are checked separately from the install: each of the
# five settings is read back, and only missing or differing ones are set.
function Get-PendingConfig {
    @($gitConfig.Keys | Where-Object { (& $git config --global $_) -ne $gitConfig[$_] })
}

function Set-GlobalConfig {
    [CmdletBinding(SupportsShouldProcess)]
    param()
    $pending = Get-PendingConfig
    if (-not $pending) {
        Write-Host 'Git global settings already set, nothing to apply'
        return
    }
    if (-not $PSCmdlet.ShouldProcess('git global config', 'Apply pending settings')) { return }
    foreach ($key in $pending) {
        & $git config --global $key $gitConfig[$key]
        if ($LASTEXITCODE -ne 0) { throw "git config $key failed: exit code $LASTEXITCODE" }
        Write-Host "Git global setting $key = $($gitConfig[$key])"
    }
    Write-Host 'Git global settings are set'
}

# Already installed and every setting is in place: Git updates are left to the user.
# The file alone is not enough to skip; the cmd folder must be on PATH as well.
if ($git -and -not (Get-PendingConfig)) {
    $cmdDir = Split-Path $git
    $onPath = @('Machine', 'User') | Where-Object {
        ([Environment]::GetEnvironmentVariable('Path', $_) -split ';' |
            ForEach-Object { $_.Trim().TrimEnd('\') }) -contains $cmdDir.TrimEnd('\')
    }
    if ($onPath) {
        Write-Host "Git is already installed with the global settings and on PATH, skipped: $($gitConfig.Keys -join ', ')"
        $global:SetupStepSkipped = $true
        return
    }
    # Machine PATH needs elevation; without it, fall back to the user PATH
    # so git works in new terminals of this account. Failing both is a
    # failure, not a skip: the module did not reach its goal state.
    $scopes = if ($git -like "$env:ProgramFiles*" -and $isElevated) { @('Machine') } else { @('User') }
    foreach ($scope in $scopes) {
        try {
            $path = [Environment]::GetEnvironmentVariable('Path', $scope)
            if ($path -and -not $path.EndsWith(';')) { $path = "$path;" }
            [Environment]::SetEnvironmentVariable('Path', "$path$cmdDir", $scope)
            Write-Host "Git is installed; added $cmdDir to the $scope PATH (open a new terminal to use git)"
            return
        } catch {
            Write-Warning "Git is installed but $cmdDir could not be added to the $scope PATH: $($_.Exception.Message)"
        }
    }
    throw "Git is installed at $git but $cmdDir could not be added to PATH" 
}

if ($git) {
    Write-Host 'Git is already installed, only setting the global settings'
} else {
    $release = Invoke-RestMethod https://api.github.com/repos/git-for-windows/git/releases/latest -UseBasicParsing
    $asset = $release.assets | Where-Object name -match '^Git-[\d.]+-64-bit\.exe$' | Select-Object -First 1
    $exe = "$env:TEMP\$($asset.name)"
    Write-Host "Downloading $(Split-Path $exe -Leaf)"
    & curl.exe -fL --progress-bar -o $exe $asset.browser_download_url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }

    $installLog = "$logDir\git-install.log"
    $installDir = if ($UserScope) { "$env:LOCALAPPDATA\Programs\Git" } else { "$env:ProgramFiles\Git" }
    # Pin the install directory: without /DIR the installer reuses a previous
    # install location from the registry, which may not be where we look next.
    $installArgs = "/VERYSILENT /NORESTART /NOCANCEL /SP- /SUPPRESSMSGBOXES /LOG=`"$installLog`" /DIR=`"$installDir`""
    if ($UserScope) {
        # Per-user install; the installer also appends Git to the user PATH
        $installArgs += ' /CURRENTUSER'
    }
    $p = Start-Process $exe -ArgumentList $installArgs -Wait -PassThru
    # Look where Git actually landed, not only where we asked: the pinned
    # directory, the other scope, and the installer's registry record.
    $candidates = @("$installDir\cmd\git.exe", $userGit, $machineGit)
    foreach ($hive in 'HKCU:', 'HKLM:') {
        $recorded = (Get-ItemProperty "$hive\SOFTWARE\GitForWindows" -ErrorAction SilentlyContinue).InstallPath
        if ($recorded) { $candidates += "$recorded\cmd\git.exe" }
    }
    $git = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $git) {
        $tail = if (Test-Path $installLog) { (Get-Content $installLog -Tail 20) -join "`n" } else { '(no installer log)' }
        throw "Git install failed: installer exit code $($p.ExitCode), git.exe not found in $($candidates -join ', '). Installer log: $installLog`n$tail"
    }
    if ($p.ExitCode -ne 0) {
        Write-Warning "Git installer exit code $($p.ExitCode), but git.exe exists: $git (log: $installLog)"
    }
    # The installer updates PATH for new processes only
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
    Write-Host "Git $($release.tag_name) setup done: $(& $git --version)"
}

# Global config goes to the elevated user's home (same account under normal UAC)
Set-GlobalConfig
