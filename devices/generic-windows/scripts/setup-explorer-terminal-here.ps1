# Add "Open PowerShell here" (여기서 PowerShell 열기) and
# "Open Command Prompt here" (여기서 명령 프롬프트 열기) to Explorer right-click menus.
# Shared by desktop and generic-windows (Windows 10/11, no version restriction).
# Folder, folder background and drive menus open the shell in that location.
# HKCU only, no admin needed; settings apply to the account running this script.
# Run with -Remove to delete only the keys this script added and restore the previous state.
# Explorer is not restarted; new menus appear on the next right-click.

param([switch]$Remove)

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
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
Write-LogConsole 'setup-explorer-terminal-here' "Environment: $($os.ProductName) build $($os.CurrentBuild), user: $env:USERNAME"

$shells = @(
    @{ KeyName = 'PowerShellHere';    MenuName = '여기서 PowerShell 열기';    Icon = 'powershell.exe'
       Command = { param($p) "powershell.exe -NoExit -Command `"Set-Location -LiteralPath '$p'`"" } }
    @{ KeyName = 'CommandPromptHere'; MenuName = '여기서 명령 프롬프트 열기'; Icon = 'cmd.exe'
       Command = { param($p) "cmd.exe /k cd /d `"$p`"" } }
)
$places = @(
    @{ Base = 'HKCU:\Software\Classes\Directory\shell';            Placeholder = '%1' }
    @{ Base = 'HKCU:\Software\Classes\Directory\Background\shell'; Placeholder = '%V' }
    @{ Base = 'HKCU:\Software\Classes\Drive\shell';                Placeholder = '%1' }
)
$targets = @()
foreach ($shell in $shells) {
    foreach ($place in $places) {
        $targets += @{
            Key       = "$($place.Base)\$($shell.KeyName)"
            MenuName  = $shell.MenuName
            Icon      = $shell.Icon
            Command   = & $shell.Command $place.Placeholder
        }
    }
}

function Get-CurrentValue($path, $name) {
    if (-not (Test-Path $path)) { return $null }
    $item = Get-Item $path
    return $item.GetValue($name)
}

if ($Remove) {
    $removed = 0
    foreach ($t in $targets) {
        if (Test-Path $t.Key) {
            $oldCommand = Get-CurrentValue "$($t.Key)\command" ''
            Write-LogConsole 'setup-explorer-terminal-here' "Removing $($t.Key) (was: $oldCommand)"
            Remove-Item $t.Key -Recurse -Force
            $removed++
        }
    }
    if ($removed -eq 0) {
        Write-LogConsole 'setup-explorer-terminal-here' 'Terminal here menus are not present, skipped'
        $global:SetupStepSkipped = $true
        return
    }
    Write-LogConsole 'setup-explorer-terminal-here' "Terminal here menus removed ($removed keys)"
    return
}

$pending = @()
foreach ($t in $targets) {
    $name = Get-CurrentValue $t.Key ''
    $iconValue = Get-CurrentValue $t.Key 'Icon'
    $command = Get-CurrentValue "$($t.Key)\command" ''
    if ($name -eq $t.MenuName -and $iconValue -eq $t.Icon -and $command -eq $t.Command) { continue }
    if ($null -ne $name -or $null -ne $command) {
        Write-LogConsole 'setup-explorer-terminal-here' "Existing different value at $($t.Key): name='$name' command='$command' (will overwrite)"
    }
    $pending += $t
}

if ($pending.Count -eq 0) {
    Write-LogConsole 'setup-explorer-terminal-here' 'Terminal here menus are already registered, skipped'
    $global:SetupStepSkipped = $true
    return
}

foreach ($t in $pending) {
    New-Item -Path "$($t.Key)\command" -Force | Out-Null
    Set-ItemProperty -Path $t.Key -Name '(default)' -Value $t.MenuName
    Set-ItemProperty -Path $t.Key -Name 'Icon' -Value $t.Icon
    Set-ItemProperty -Path "$($t.Key)\command" -Name '(default)' -Value $t.Command
    Write-LogConsole 'setup-explorer-terminal-here' "Registered $($t.Key)"
}
Write-LogConsole 'setup-explorer-terminal-here' 'Terminal here menus registered (PowerShell and Command Prompt; folder, folder background, drive)'
