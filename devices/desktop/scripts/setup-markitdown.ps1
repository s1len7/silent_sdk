# Setup MarkItDown (Microsoft, uv tool): install the markitdown command so
# PDF and Office documents can be converted to Markdown before an agent
# reads them, which uses fewer tokens than uploading the original file.
# Only the pdf/docx/pptx/xlsx extras are installed; the [all] extra pulls
# in Azure, speech and YouTube integrations that send data outside.
# The version is pinned because MarkItDown is still 0.1.x beta.
# Docs: https://github.com/microsoft/markitdown
# Telemetry: MarkItDown itself has none. Its magika dependency uses ONNX
# Runtime, whose telemetry is on by default, so the ORT_DISABLE_TELEMETRY
# user environment variable is set to 1 here and checked on reruns.

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$markitdownVersion = '0.1.10'
$markitdownPackage = "markitdown[pdf,docx,pptx,xlsx]==$markitdownVersion"

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-telemetry.ps1')
$envChanged = Set-UserEnvValue 'ORT_DISABLE_TELEMETRY' '1'
$env:ORT_DISABLE_TELEMETRY = '1'

# uv tool installs commands into ~/.local/bin and winget links uv into
# WinGet\Links; a fresh install only updates PATH for new processes
foreach ($dir in "$env:USERPROFILE\.local\bin", "$env:LOCALAPPDATA\Microsoft\WinGet\Links") {
    if ((Test-Path $dir) -and (($env:Path -split ';') -notcontains $dir)) { $env:Path = "$dir;$env:Path" }
}

function Invoke-Logged {
    param([string]$File, [string[]]$Arguments, [string]$LogFile)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $File @Arguments 2>&1 | ForEach-Object {
            Write-Host $_
            $_ | Out-File -FilePath $LogFile -Append -Encoding utf8
        }
        return $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previous
    }
}

function Get-MarkItDownVersion {
    param([string]$Path)
    if (-not $Path) { return $null }
    try { $output = (& $Path --version 2>$null) -join ' ' } catch { return $null }
    if ($output -match '(\d+\.\d+\.\d+)') { return $Matches[1] }
    return $null
}

# The user PATH must contain the uv tool bin, or a new terminal cannot
# find markitdown even though this process can
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
$toolBin = "$env:USERPROFILE\.local\bin"
$pathChanged = $false
if (($userPath -split ';') -notcontains $toolBin) {
    [Environment]::SetEnvironmentVariable('Path', "$toolBin;$userPath", 'User')
    Write-Host "Added $toolBin to the user PATH (applies to new terminals)"
    $pathChanged = $true
}

# Version alone does not prove the extras are installed; check the
# packages each extra brings into the uv tool environment
$uvForCheck = (Get-Command uv.exe -ErrorAction SilentlyContinue).Source
$toolDir = if ($uvForCheck) { (& $uvForCheck tool dir 2>$null | Select-Object -First 1) } else { $null }
$sitePackages = if ($toolDir) { Join-Path $toolDir 'markitdown\Lib\site-packages' } else { $null }
$extrasPresent = @('pdfminer', 'mammoth', 'pptx', 'openpyxl') |
    ForEach-Object { $sitePackages -and (Test-Path (Join-Path $sitePackages $_)) }
$extrasOk = $extrasPresent -notcontains $false

$markitdownPath = (Get-Command markitdown.exe -ErrorAction SilentlyContinue).Source
$installedVersion = Get-MarkItDownVersion $markitdownPath
if ($markitdownPath -and $installedVersion -eq $markitdownVersion -and $extrasOk -and -not $envChanged -and -not $pathChanged) {
    Write-Host "MarkItDown $markitdownVersion is already installed, skipped: $markitdownPath"
    $global:SetupStepSkipped = $true
    return
}

if (-not $markitdownPath -or $installedVersion -ne $markitdownVersion -or -not $extrasOk) {
    $uv = (Get-Command uv.exe -ErrorAction SilentlyContinue).Source
    if (-not $uv) {
        # uv is not installed by another step yet, so install it here (winget)
        $winget = "$env:LOCALAPPDATA\Microsoft\WindowsApps\winget.exe"
        if (-not (Test-Path $winget)) { $winget = (Get-Command winget -ErrorAction SilentlyContinue).Source }
        if (-not $winget) { throw 'winget not found. Run setup-winget.ps1 first' }
        Write-Host 'Installing uv (winget astral-sh.uv)'
        $uvLog = Join-Path $logDir 'uv-install.log'
        $code = Invoke-Logged $winget @('install', '--id', 'astral-sh.uv', '--exact', '-s', 'winget', '--silent', '--accept-package-agreements', '--accept-source-agreements') $uvLog
        if ($code -ne 0) { throw "winget install astral-sh.uv failed: exit code $code (log: $uvLog)" }
        $links = "$env:LOCALAPPDATA\Microsoft\WinGet\Links"
        if (($env:Path -split ';') -notcontains $links) { $env:Path = "$links;$env:Path" }
        $uv = (Get-Command uv.exe -ErrorAction SilentlyContinue).Source
        if (-not $uv) { throw 'uv not found after winget install. Open a new terminal and rerun this step' }
    }
    Write-Host "Installing MarkItDown $markitdownVersion (uv tool, $markitdownPackage)"
    $installLog = Join-Path $logDir 'markitdown-install.log'
    $code = Invoke-Logged $uv @('tool', 'install', '--force', $markitdownPackage) $installLog
    if ($code -ne 0) { throw "uv tool install $markitdownPackage failed: exit code $code (log: $installLog)" }
    $markitdownPath = (Get-Command markitdown.exe -ErrorAction SilentlyContinue).Source
    if (-not $markitdownPath) { throw "markitdown not found after install (uv tool bin: $env:USERPROFILE\.local\bin)" }
    $installedVersion = Get-MarkItDownVersion $markitdownPath
    if ($installedVersion -ne $markitdownVersion) {
        throw "markitdown version is '$installedVersion', expected $markitdownVersion"
    }
}

Write-Host "MarkItDown $installedVersion setup done: $markitdownPath"
Write-Host 'Use: markitdown <document> -o <output.md>, then give the Markdown to the agent'
Write-Host 'Note: scanned PDFs and image/graph-heavy documents still need the original checked'
if ($envChanged) {
    Write-Host 'ORT_DISABLE_TELEMETRY was set for new terminals; already running programs keep the old value until they restart'
}
