# Install the VS Code extensions for the current user. Run after setup-vscode.ps1.
# Under the elevated setup the extensions still go to the same user's profile (%USERPROFILE%\.vscode\extensions).

# silent-log: status lines go through Write-LogConsole; fall back to plain
# Write-Host output when the helper is not available (standalone copy).
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLog = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLog -and (Test-Path -LiteralPath $silentLog)) { . $silentLog }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
    Remove-Variable silentLog -ErrorAction SilentlyContinue
}

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$extensions = @(
    # Microsoft language
    'ms-vscode.powershell'
    'ms-python.python'
    'ms-python.vscode-pylance'
    'ms-python.debugpy'
    'ms-python.black-formatter'
    # Microsoft remote
    'ms-vscode-remote.remote-ssh'
    'ms-vscode-remote.remote-ssh-edit'
    'ms-vscode-remote.remote-wsl'
    'ms-vscode-remote.remote-containers'
    'ms-vscode-remote.vscode-remote-extensionpack'
    'ms-vscode.remote-explorer'
    'ms-vscode.remote-repositories'
    'ms-vscode.remote-server'
    'ms-vscode.azure-repos'
    # Microsoft containers
    'ms-azuretools.vscode-containers'
    'ms-azuretools.vscode-docker'
    # Microsoft C/C++
    'ms-vscode.cpptools'
    'ms-vscode.cpptools-extension-pack'
    'ms-vscode.cmake-tools'
    'ms-vscode.cpp-devtools'
    'ms-vscode.cpptools-themes'
    # Microsoft data and notebooks
    'ms-toolsai.jupyter'
    'ms-toolsai.jupyter-keymap'
    'ms-toolsai.jupyter-renderers'
    'ms-toolsai.vscode-jupyter-cell-tags'
    'ms-toolsai.vscode-jupyter-slideshow'
    'ms-toolsai.datawrangler'
    # Microsoft other
    'ms-vscode.live-server'
    # AI agents
    'anthropic.claude-code'
    'saoudrizwan.claude-dev'
    'kilocode.kilo-code'
    'continue.continue'
    'openai.chatgpt'
    'openai.codex-audio'
    'google.geminicodeassist'
    'google.google-antigravity'
    # Official other
    'github.codespaces'
    'github.remotehub'
    'google.colab'
    'docker.docker'
    # Embedded
    'platformio.platformio-ide'
    # Community
    'mechatroner.rainbow-csv'
    'jmwerk.sftpresso'
    'yzane.markdown-pdf'
)

# VS Code command line (system or per-user install)
$code = "$env:ProgramFiles\Microsoft VS Code\bin\code.cmd", "$env:LOCALAPPDATA\Programs\Microsoft VS Code\bin\code.cmd" |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $code) { throw 'VS Code not found. Run setup-vscode.ps1 first' }

# Run code.cmd through cmd so its stderr notices do not become PowerShell errors (Windows PowerShell 5.1)
function Invoke-Code($arguments) {
    $out = cmd /c "`"$code`" $arguments 2>&1"
    if ($LASTEXITCODE -ne 0) { throw "code $arguments failed: exit code $LASTEXITCODE`n$($out -join "`n")" }
    $out
}

$installed = @(Invoke-Code '--list-extensions' | ForEach-Object { $_.Trim().ToLowerInvariant() })
$missing = @($extensions | Where-Object { $installed -notcontains $_ })
if (-not $missing) {
    Write-LogConsole 'setup-vscode-extensions' "VS Code extensions are already installed, skipped: $($extensions.Count) extensions"
    $global:SetupStepSkipped = $true
    return
}

# Install what is missing and keep going, so one bad extension does not block the rest
$failed = @()
foreach ($extension in $missing) {
    Write-LogConsole 'setup-vscode-extensions' "Installing VS Code extension $extension"
    try {
        Invoke-Code "--install-extension $extension" | Out-Null
    } catch {
        Write-Warning "Failed to install VS Code extension $extension`: $_"
        $failed += $extension
    }
}

$installed = @(Invoke-Code '--list-extensions' | ForEach-Object { $_.Trim().ToLowerInvariant() })
$failed += @($extensions | Where-Object { $installed -notcontains $_ -and $failed -notcontains $_ })
if ($failed) { throw "VS Code extensions not installed: $($failed -join ', ')" }
Write-LogConsole 'setup-vscode-extensions' "VS Code extensions setup done: $($extensions.Count) extensions"
