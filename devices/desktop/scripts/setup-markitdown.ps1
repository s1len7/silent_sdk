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
$pathVerifyLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-path-verify.ps1' }
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-markitdown' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$markitdownVersion = '0.1.10'
$markitdownPackage = "markitdown[pdf,docx,pptx,xlsx]==$markitdownVersion"

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-telemetry.ps1')
. (Join-Path $PSScriptRoot 'lib-addon.ps1')
$envChanged = Set-UserEnvValue 'ORT_DISABLE_TELEMETRY' '1'
$env:ORT_DISABLE_TELEMETRY = '1'

# uv tool installs commands into ~/.local/bin, and the standalone uv
# installer puts uv there too. WinGet\Links stays in the session PATH so a
# winget-installed uv from an older setup is still found. A fresh install
# only updates PATH for new processes
foreach ($dir in "$env:USERPROFILE\.local\bin", "$env:LOCALAPPDATA\Microsoft\WinGet\Links") {
    if ((Test-Path $dir) -and (($env:Path -split ';') -notcontains $dir)) { $env:Path = "$dir;$env:Path" }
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
    Test-FreshCommandPath 'markitdown'
    Write-LogConsole 'setup-markitdown' "Added $toolBin to the user PATH (applies to new terminals)"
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
    Write-LogConsole 'setup-markitdown' "MarkItDown $markitdownVersion is already installed, skipped: $markitdownPath"
    $global:SetupStepSkipped = $true
    Test-FreshCommandPath 'markitdown'
    return
}

if (-not $markitdownPath -or $installedVersion -ne $markitdownVersion -or -not $extrasOk) {
    $uv = (Get-Command uv.exe -ErrorAction SilentlyContinue).Source
    if (-not $uv) {
        # uv is not installed by another step yet, so install it here with the
        # official standalone installer. It puts uv/uvx/uvw in ~/.local/bin and
        # adds that folder to the user PATH (new terminals only; already
        # running programs keep the old PATH until they restart).
        # Docs: https://docs.astral.sh/uv/getting-started/installation/
        Write-LogConsole 'setup-markitdown' 'Installing uv (official standalone installer, ~/.local/bin)'
        $uvLog = Join-Path $logDir 'uv-install.log'
        $installer = Join-Path $env:TEMP 'uv-install.ps1'
        & curl.exe -fL --progress-bar -o $installer 'https://astral.sh/uv/install.ps1'
        if ($LASTEXITCODE -ne 0) { throw "Downloading the uv installer failed: exit code $LASTEXITCODE" }
        # Child process: the installer may call exit, which would end this step early
        $previous = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $installer 2>&1 | Tee-Object -FilePath $uvLog
        } finally {
            $ErrorActionPreference = $previous
        }
        if ($LASTEXITCODE -ne 0) { throw "uv standalone installer failed: exit code $LASTEXITCODE (log: $uvLog)" }
        $toolBin = "$env:USERPROFILE\.local\bin"
        if (($env:Path -split ';') -notcontains $toolBin) { $env:Path = "$toolBin;$env:Path" }
        $uv = (Get-Command uv.exe -ErrorAction SilentlyContinue).Source
        if (-not $uv) { throw "uv not found after install: $toolBin\uv.exe" }
        # The installer adds ~/.local/bin to the user PATH itself; repair it when missing
        $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
        if (($userPath -split ';') -notcontains $toolBin) {
            [Environment]::SetEnvironmentVariable('Path', "$toolBin;$userPath", 'User')
            Test-FreshCommandPath 'markitdown'
            Write-LogConsole 'setup-markitdown' "Added $toolBin to the user PATH (applies to new terminals)"
        }
    }
    Write-LogConsole 'setup-markitdown' "Installing MarkItDown $markitdownVersion (uv tool, $markitdownPackage)"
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

Write-LogConsole 'setup-markitdown' "MarkItDown $installedVersion setup done: $markitdownPath"
Write-Host 'Use: markitdown <document> -o <output.md>, then give the Markdown to the agent'
Write-Host 'Note: scanned PDFs and image/graph-heavy documents still need the original checked'
if ($envChanged) {
    Write-LogConsole 'setup-markitdown' 'ORT_DISABLE_TELEMETRY was set for new terminals; already running programs keep the old value until they restart'
}
