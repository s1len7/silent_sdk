# Turn the fluent-korean Korean-writing instructions on or off for every AI
# agent on this PC, or show the current state.
#
#   toggle-fluent-korean.ps1 on  [agent]   insert or refresh the block
#   toggle-fluent-korean.ps1 off [agent]   remove the block
#   toggle-fluent-korean.ps1 status        show ON / STALE / OFF per agent
#
# The agent table (names, home folders, global instruction files) comes from
# devices\desktop\scripts\lib-agent-rules.ps1, the same table that applies
# the silent_sdk rules, so a new agent added there is covered here too.
# The block body is fluent-korean.md next to this script. Editing that file
# makes every agent STALE until 'on' runs again.
# on/off choices are recorded in tools/fluent-korean/fluent-korean.state so the
# setup module does not undo them; status always reads the real files.
[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSAvoidAssignmentToAutomaticVariable', '', Justification = 'lib-agent-rules.ps1 resolves repo paths from the caller PSScriptRoot, so it is pointed at the lib folder while sourcing')]
param(
    [Parameter(Mandatory = $true)][ValidateSet('on', 'off', 'status')][string]$Action,
    [string]$Agent
)
$ErrorActionPreference = 'Stop'

$script:FluentDir = $PSScriptRoot
# lib-agent-rules.ps1 resolves repo paths from $PSScriptRoot, which PowerShell
# takes from the calling script, so point it at the lib folder while sourcing
$PSScriptRoot = Join-Path $script:FluentDir '..\..\devices\desktop\scripts'
. (Join-Path $PSScriptRoot 'lib-agent-rules.ps1')
$PSScriptRoot = $script:FluentDir
. (Join-Path (Split-Path -Parent (Split-Path -Parent $script:FluentDir)) 'tools\silent-log\silent-log.ps1')

$script:FluentStart = '<!-- silent_sdk:fluent-korean:start -->'
$script:FluentEnd = '<!-- silent_sdk:fluent-korean:end -->'
$script:FluentBodyPath = Join-Path $script:FluentDir 'fluent-korean.md'
$script:FluentStatePath = Join-Path $PSScriptRoot 'fluent-korean.state'
$utf8NoBom = New-Object Text.UTF8Encoding($false)

function Get-FluentBlock {
    $body = [IO.File]::ReadAllText($script:FluentBodyPath, [Text.Encoding]::UTF8).Trim()
    "$script:FluentStart`n$body`n$script:FluentEnd"
}

function Get-AgentFile($agent) {
    if ($agent.Name -eq 'OpenClaw') {
        return Join-Path (Get-AgentRulesOpenClawWorkspace) 'AGENTS.md'
    }
    $agent.File
}

# ON: block present and current. STALE: block present but body differs.
# OFF: no block. NOT INSTALLED: no agent home folder.
function Get-FluentState($agent, [string]$block) {
    if (-not (Test-Path $agent.Home)) { return 'NOT INSTALLED' }
    $file = Get-AgentFile $agent
    if (-not (Test-Path -LiteralPath $file)) { return 'OFF' }
    $existing = [IO.File]::ReadAllText($file, [Text.Encoding]::UTF8)
    $start = $existing.IndexOf($script:FluentStart, [StringComparison]::Ordinal)
    $end = $existing.IndexOf($script:FluentEnd, [StringComparison]::Ordinal)
    if ($start -lt 0 -or $end -le $start) { return 'OFF' }
    $oldBlock = $existing.Substring($start, $end + $script:FluentEnd.Length - $start)
    if ($oldBlock -ceq $block) { 'ON' } else { 'STALE' }
}

function Write-FileAtomic([string]$path, [string]$text) {
    New-Item -ItemType Directory -Force (Split-Path $path) | Out-Null
    $tmp = "$path.tmp-$PID"
    [IO.File]::WriteAllText($tmp, $text, $utf8NoBom)
    Move-Item -Force $tmp $path
}

function Set-FluentStateRecord {
    [CmdletBinding(SupportsShouldProcess)]
    param([string]$name, [string]$value)
    if (-not $PSCmdlet.ShouldProcess($script:FluentStatePath, "record $name=$value")) { return }
    $lines = @()
    if (Test-Path -LiteralPath $script:FluentStatePath) {
        $lines = @([IO.File]::ReadAllLines($script:FluentStatePath) |
            Where-Object { $_ -and -not $_.StartsWith("$name=") })
    }
    $lines += "$name=$value"
    Write-FileAtomic -path $script:FluentStatePath -text (($lines | Sort-Object) -join "`n") + "`n"
}

function Invoke-FluentOn($agent, [string]$block) {
    $file = Get-AgentFile $agent
    $existing = if (Test-Path -LiteralPath $file) { [IO.File]::ReadAllText($file, [Text.Encoding]::UTF8) } else { '' }
    $start = $existing.IndexOf($script:FluentStart, [StringComparison]::Ordinal)
    $end = $existing.IndexOf($script:FluentEnd, [StringComparison]::Ordinal)
    if ($start -ge 0 -and $end -gt $start) {
        $oldBlock = $existing.Substring($start, $end + $script:FluentEnd.Length - $start)
        if ($oldBlock -ceq $block) {
            Write-LogConsole 'fluent-korean' "$($agent.Name): already ON"
        } else {
            Write-FileAtomic -path $file -text ($existing.Substring(0, $start) + $block + $existing.Substring($end + $script:FluentEnd.Length))
            Write-LogConsole 'fluent-korean' "$($agent.Name): refreshed the fluent-korean block in $file"
        }
    } else {
        $separator = if (-not $existing) { '' } elseif ($existing.EndsWith("`n")) { "`n" } else { "`n`n" }
        Write-FileAtomic -path $file -text ($existing + $separator + $block + "`n")
        Write-LogConsole 'fluent-korean' "$($agent.Name): added the fluent-korean block to $file"
    }
    Set-FluentStateRecord $agent.Name 'on'
}

function Invoke-FluentOff($agent) {
    $file = Get-AgentFile $agent
    if (Test-Path -LiteralPath $file) {
        $existing = [IO.File]::ReadAllText($file, [Text.Encoding]::UTF8)
        $start = $existing.IndexOf($script:FluentStart, [StringComparison]::Ordinal)
        $end = $existing.IndexOf($script:FluentEnd, [StringComparison]::Ordinal)
        if ($start -ge 0 -and $end -gt $start) {
            $after = $existing.Substring($end + $script:FluentEnd.Length)
            $before = $existing.Substring(0, $start)
            # Drop the blank line that separated the block from what came before
            if ($before.EndsWith("`n`n")) { $before = $before.Substring(0, $before.Length - 1) }
            if ($after.StartsWith("`n")) { $after = $after.Substring(1) }
            Write-FileAtomic -path $file -text ($before + $after)
            Write-LogConsole 'fluent-korean' "$($agent.Name): removed the fluent-korean block from $file"
        } else {
            Write-LogConsole 'fluent-korean' "$($agent.Name): already OFF"
        }
    } else {
        Write-LogConsole 'fluent-korean' "$($agent.Name): already OFF"
    }
    Set-FluentStateRecord $agent.Name 'off'
}

$block = Get-FluentBlock
$names = @($script:AgentRulesTable.Keys | Sort-Object)
if ($Agent) {
    $matched = @($names | Where-Object { $_ -ieq $Agent })
    if (-not $matched) {
        throw "Unknown agent '$Agent'. Known agents: $($names -join ', ')"
    }
    $names = $matched
}

foreach ($name in $names) {
    # Not $agent: that name is the typed [string] parameter above
    $entry = $script:AgentRulesTable[$name]
    $state = Get-FluentState $entry $block
    switch ($Action) {
        'status' { Write-Host ("{0,-16} {1}" -f $name, $state) }
        'on' {
            if ($state -eq 'NOT INSTALLED') { Write-LogConsole 'fluent-korean' "$name`: not installed, skipped" }
            else { Invoke-FluentOn $entry $block }
        }
        'off' {
            if ($state -eq 'NOT INSTALLED') { Write-LogConsole 'fluent-korean' "$name`: not installed, skipped" }
            else { Invoke-FluentOff $entry }
        }
    }
}
if ($Action -ne 'status') {
    Write-LogConsole 'fluent-korean' 'Start a new agent session for the change to take effect'
}
