# Setup Python for the current user (NOT added to PATH; use the py launcher) and data analysis packages.
# Installs the newest patch of $minor that still ships a Windows installer
# (security-only releases are source-only on python.org).

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# Installer logs go to the setup log folder (TEMP when run alone)
$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }

$minor    = '3.12'  # Most used Python version by package downloads (pypistats)
$packages = 'tqdm', 'pandas', 'matplotlib', 'seaborn', 'scikit-learn', 'ipykernel', 'openpyxl', 'requests'

# Per-user default install folder (same user even when setup.ps1 runs elevated via UAC)
$dir    = "$env:LOCALAPPDATA\Programs\Python\Python$($minor -replace '\.', '')"
$python = "$dir\python.exe"

# Packages from $packages that pip does not list as installed (compared like pip: case and _/- insensitive)
function Get-MissingPackages {
    $freeze = & $python -m pip list --format=freeze --disable-pip-version-check
    if ($LASTEXITCODE -ne 0) { throw "pip list failed: exit code $LASTEXITCODE" }
    $installed = $freeze |
        ForEach-Object { ($_ -split '==')[0].ToLower().Replace('_', '-') }
    @($packages | Where-Object { $installed -notcontains $_.ToLower() })
}

if (Test-Path $python) {
    $missing = Get-MissingPackages
    if (-not $missing) {
        # Python itself is not upgraded here. It is deliberately not on PATH,
        # so the py launcher is the entry point; warn when it is missing.
        $launcher = "$env:LOCALAPPDATA\Programs\Python\Launcher\py.exe", "$env:WINDIR\py.exe" |
            Where-Object { Test-Path $_ } | Select-Object -First 1
        if (-not $launcher) {
            Write-Warning "Python $minor is installed but the py launcher is missing; run it by full path: $python"
        }
        Write-LogConsole 'setup-python' "Python $minor and all packages are already installed, skipped: $dir"
        $global:SetupStepSkipped = $true
        return
    }
    Write-LogConsole 'setup-python' "Python $minor is already installed, installing missing packages: $($missing -join ', ')"
} else {
    $base = 'https://www.python.org/ftp/python'
    $html = (Invoke-WebRequest "$base/" -UseBasicParsing -TimeoutSec 60).Content
    $versions = [regex]::Matches($html, "href=""($([regex]::Escape($minor))\.\d+)/""") |
        ForEach-Object { [version]$_.Groups[1].Value } | Sort-Object -Descending -Unique

    $version = $null
    foreach ($v in $versions) {
        try {
            Invoke-WebRequest "$base/$v/python-$v-amd64.exe" -Method Head -UseBasicParsing -TimeoutSec 30 | Out-Null
            $version = $v
            break
        } catch {
            # No Windows installer for this patch, try the previous one
            Write-Verbose "No Windows installer for Python $v; trying the previous patch."
        }
    }
    if (-not $version) { throw "No Windows installer found for Python $minor" }

    $exe = "$env:TEMP\python-$version-amd64.exe"
    Write-LogConsole 'setup-python' "Downloading $(Split-Path $exe -Leaf)"
    & curl.exe -fL --progress-bar -o $exe "$base/$version/python-$version-amd64.exe"
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }

    $installArgs = "/quiet InstallAllUsers=0 InstallLauncherAllUsers=0 TargetDir=`"$dir`" PrependPath=0 AppendPath=0 Include_test=0 /log `"$logDir\python-install.log`""
    $p = Start-Process $exe -ArgumentList $installArgs -Wait -PassThru
    if ($p.ExitCode -notin 0, 3010) { throw "Python installer failed: exit code $($p.ExitCode)" }
    Write-LogConsole 'setup-python' "Python $version setup done: $dir (not in PATH, run with: py -$minor)"
}

$toInstall = if ($missing) { $missing } else { $packages }
& $python -m pip install --disable-pip-version-check --log "$logDir\pip-install.log" @toInstall
if ($LASTEXITCODE -ne 0) { throw "pip install failed: exit code $LASTEXITCODE" }
Write-LogConsole 'setup-python' "Python packages installed: $($toInstall -join ', ')"
