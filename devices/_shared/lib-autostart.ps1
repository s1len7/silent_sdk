# Shared scheduled-task registration for setup modules and tools.
# Dot-source this file, then call Register-AutostartTask with the task
# definition. Only the parameters passed are applied, so a migrated module
# registers exactly the task it registered before: no trigger, principal,
# or settings object is added unless the caller asks for one.
#
# Trigger kinds: Logon (default), Once (-OnceAt or -OnceInMinutes),
# Daily (-DailyAt), None (manual start only, e.g. a session launcher).
# Headless actions stay the caller's choice of Execute/Argument; the
# convention is conhost.exe with a --headless argument.

# silent-log: status lines go through Write-LogConsole; fall back to plain
# Write-Host output when the helper is not available (standalone copy).
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLog = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\\..\\tools\\silent-log\\silent-log.ps1' }
    if ($silentLog -and (Test-Path -LiteralPath $silentLog)) { . $silentLog }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
    Remove-Variable silentLog -ErrorAction SilentlyContinue
}

function Register-AutostartTask {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$TaskName,

        [Parameter(Mandatory = $true)]
        [string]$Execute,

        [string]$Argument,
        [string]$WorkingDirectory,

        [ValidateSet('Logon', 'Once', 'Daily', 'None')]
        [string]$Trigger = 'Logon',
        # Logon trigger user; omitted means any user logging on
        [string]$TriggerUser,
        [datetime]$OnceAt,
        [int]$OnceInMinutes,
        $DailyAt,
        [int]$RepetitionIntervalMinutes,

        # Principal is created only when LogonType or RunLevel is passed
        [string]$LogonType,
        [string]$RunLevel,
        [string]$PrincipalUserId = $env:USERNAME,

        # Settings object is created only when a settings parameter is passed
        [int]$RestartCount,
        [int]$RestartIntervalMinutes,
        [TimeSpan]$ExecutionTimeLimit,
        [string]$MultipleInstances,
        [switch]$AllowStartIfOnBatteries,
        [switch]$DontStopIfGoingOnBatteries,
        [switch]$StartWhenAvailable
    )

    $actionParams = @{ Execute = $Execute }
    if ($PSBoundParameters.ContainsKey('Argument')) { $actionParams.Argument = $Argument }
    if ($PSBoundParameters.ContainsKey('WorkingDirectory')) { $actionParams.WorkingDirectory = $WorkingDirectory }
    $action = New-ScheduledTaskAction @actionParams

    $registerParams = @{ TaskName = $TaskName; Action = $action; Force = $true }

    switch ($Trigger) {
        'Logon' {
            $triggerParams = @{ AtLogOn = $true }
            if ($PSBoundParameters.ContainsKey('TriggerUser')) { $triggerParams.User = $TriggerUser }
            $registerParams.Trigger = New-ScheduledTaskTrigger @triggerParams
        }
        'Once' {
            $at = if ($PSBoundParameters.ContainsKey('OnceAt')) { $OnceAt } else { (Get-Date).AddMinutes($OnceInMinutes) }
            $triggerParams = @{ Once = $true; At = $at }
            if ($PSBoundParameters.ContainsKey('RepetitionIntervalMinutes')) {
                $triggerParams.RepetitionInterval = New-TimeSpan -Minutes $RepetitionIntervalMinutes
            }
            $registerParams.Trigger = New-ScheduledTaskTrigger @triggerParams
        }
        'Daily' {
            $registerParams.Trigger = New-ScheduledTaskTrigger -Daily -At $DailyAt
        }
        'None' { }
    }

    if ($PSBoundParameters.ContainsKey('LogonType') -or $PSBoundParameters.ContainsKey('RunLevel')) {
        $principalParams = @{ UserId = $PrincipalUserId }
        if ($PSBoundParameters.ContainsKey('LogonType')) { $principalParams.LogonType = $LogonType }
        if ($PSBoundParameters.ContainsKey('RunLevel')) { $principalParams.RunLevel = $RunLevel }
        $registerParams.Principal = New-ScheduledTaskPrincipal @principalParams
    }

    $settingsParams = @{}
    if ($PSBoundParameters.ContainsKey('RestartCount')) { $settingsParams.RestartCount = $RestartCount }
    if ($PSBoundParameters.ContainsKey('RestartIntervalMinutes')) {
        $settingsParams.RestartInterval = New-TimeSpan -Minutes $RestartIntervalMinutes
    }
    if ($PSBoundParameters.ContainsKey('ExecutionTimeLimit')) { $settingsParams.ExecutionTimeLimit = $ExecutionTimeLimit }
    if ($PSBoundParameters.ContainsKey('MultipleInstances')) { $settingsParams.MultipleInstances = $MultipleInstances }
    if ($AllowStartIfOnBatteries) { $settingsParams.AllowStartIfOnBatteries = $true }
    if ($DontStopIfGoingOnBatteries) { $settingsParams.DontStopIfGoingOnBatteries = $true }
    if ($StartWhenAvailable) { $settingsParams.StartWhenAvailable = $true }
    if ($settingsParams.Count -gt 0) {
        $registerParams.Settings = New-ScheduledTaskSettingsSet @settingsParams
    }

    Register-ScheduledTask @registerParams | Out-Null
}
