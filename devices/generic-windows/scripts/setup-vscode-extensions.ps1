# Install the VS Code extensions for the current user. Run after setup-vscode.ps1.
# Under the elevated setup the extensions still go to the same user's profile (%USERPROFILE%\.vscode\extensions).

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$extensions = @(
    'anthropic.claude-code'
    'continue.continue'
    'docker.docker'
    'github.codespaces'
    'github.remotehub'
    'google.colab'
    'google.geminicodeassist'
    'google.google-antigravity'
    'kilocode.kilo-code'
    'mechatroner.rainbow-csv'
    'ms-azuretools.vscode-containers'
    'ms-azuretools.vscode-docker'
    'ms-python.black-formatter'
    'ms-python.debugpy'
    'ms-python.python'
    'ms-python.vscode-pylance'
    'ms-toolsai.datawrangler'
    'ms-toolsai.jupyter'
    'ms-toolsai.jupyter-keymap'
    'ms-toolsai.jupyter-renderers'
    'ms-toolsai.vscode-jupyter-cell-tags'
    'ms-toolsai.vscode-jupyter-slideshow'
    'ms-vscode-remote.remote-containers'
    'ms-vscode-remote.remote-ssh'
    'ms-vscode-remote.remote-ssh-edit'
    'ms-vscode-remote.remote-wsl'
    'ms-vscode-remote.vscode-remote-extensionpack'
    'ms-vscode.azure-repos'
    'ms-vscode.cmake-tools'
    'ms-vscode.cpp-devtools'
    'ms-vscode.cpptools'
    'ms-vscode.cpptools-extension-pack'
    'ms-vscode.cpptools-themes'
    'ms-vscode.live-server'
    'ms-vscode.powershell'
    'ms-vscode.remote-explorer'
    'ms-vscode.remote-repositories'
    'ms-vscode.remote-server'
    'jmwerk.sftpresso'
    'openai.chatgpt'
    'openai.codex-audio'
    'platformio.platformio-ide'
    'saoudrizwan.claude-dev'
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
    Write-Host "VS Code extensions are already installed, skipped: $($extensions.Count) extensions"
    $global:SetupStepSkipped = $true
    return
}

# Install what is missing and keep going, so one bad extension does not block the rest
$failed = @()
foreach ($extension in $missing) {
    Write-Host "Installing VS Code extension $extension"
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
Write-Host "VS Code extensions setup done: $($extensions.Count) extensions"
