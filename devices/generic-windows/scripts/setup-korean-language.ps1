# Make Korean the display (UI) language and ensure Korean input is available.
# Display language needs the Korean language pack: Install-Language on
# Windows 10 20H2+ / Windows 11 (administrator rights required), or the
# Language.Basic capability on older Windows 10 without that cmdlet.
# Adding Korean to the user language list (input) is per-user and needs no
# admin rights. The display change applies after sign-out and sign-in.
# Home Single Language / Country Specific editions cannot add a display
# language, so only the input part is applied there.
# Already Korean display + input ends as SKIP; a needed pack without admin
# rights is reported and skipped after the input part is applied.

$ErrorActionPreference = 'Stop'
$koreanTag = 'ko-KR'
# Microsoft Korean IME input method tip (LCID 0412)
$koreanTip = '0412:{A028AE76-01B1-46C2-99C4-ACD9858AE02F}{B5FE1F02-D5F2-4445-9C03-C568F23C99A1}'

function Skip-Step($reason) {
    Write-Host "Korean language setup skipped: $reason"
    $global:SetupStepSkipped = $true
}

function Test-KoreanTag($tag) {
    return ($tag -and $tag -like 'ko*')
}

function Get-LanguageState {
    $override = $null
    try { $override = (Get-WinUILanguageOverride).Name } catch { $override = $null }
    $list = @(Get-WinUserLanguageList)
    $korean = $list | Where-Object { Test-KoreanTag $_.LanguageTag } | Select-Object -First 1
    $muiInstalled = Test-Path 'HKLM:\SYSTEM\CurrentControlSet\Control\MUI\UILanguages\ko-KR'
    # Display is done only when the override or the current UI culture is
    # Korean; the first user language alone does not prove the UI language
    $uiCulture = [System.Globalization.CultureInfo]::CurrentUICulture.Name
    $displayDone = $muiInstalled -and ((Test-KoreanTag $override) -or
        (-not $override -and (Test-KoreanTag $uiCulture)))
    $inputDone = [bool]($korean -and @($korean.InputMethodTips).Count)
    [pscustomobject]@{
        Override     = $override
        Tags         = @($list | ForEach-Object { $_.LanguageTag })
        MuiInstalled = $muiInstalled
        DisplayDone  = [bool]$displayDone
        InputDone    = $inputDone
    }
}

function Invoke-WithHeartbeat {
    # Long downloads (language pack from Windows Update) show no progress of
    # their own, so run as a job and print elapsed time every 15 seconds,
    # like the download progress the git/vscode/nodejs modules show.
    param(
        [Parameter(Mandatory)][string]$Label,
        [Parameter(Mandatory)][scriptblock]$ScriptBlock,
        [int]$TimeoutMinutes = 60
    )
    Write-Host "$Label (download from Windows Update, typically 5-15 minutes)"
    $job = Start-Job -ScriptBlock $ScriptBlock
    $watch = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        while ($job.State -eq 'Running') {
            if ($watch.Elapsed.TotalMinutes -ge $TimeoutMinutes) {
                Stop-Job $job
                throw "$Label timed out after $TimeoutMinutes minutes"
            }
            Wait-Job $job -Timeout 15 | Out-Null
            if ($job.State -eq 'Running') {
                Write-Host ("  still running: {0:mm\:ss} elapsed" -f $watch.Elapsed)
            }
        }
        $output = Receive-Job $job -ErrorAction Stop
        if ($job.State -ne 'Completed') {
            throw "$Label failed: job state $($job.State)"
        }
        if ($output) { Write-Host ($output | Out-String).Trim() }
    } finally {
        Remove-Job $job -Force -ErrorAction SilentlyContinue
        $watch.Stop()
    }
    Write-Host ("{0} done in {1:mm\:ss}" -f $Label, $watch.Elapsed)
}

$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
$state = Get-LanguageState
Write-Host "Environment: $($os.ProductName) build $($os.CurrentBuild) edition $($os.EditionID), admin session: $isAdmin"
Write-Host "Language state: UI culture $([System.Globalization.CultureInfo]::CurrentUICulture.Name), override '$($state.Override)', user languages [$($state.Tags -join ', ')], Korean pack installed: $($state.MuiInstalled)"

if ($state.DisplayDone -and $state.InputDone) {
    Skip-Step 'display language and input are already Korean'
    return
}

$singleLanguage = $os.EditionID -in @('CoreSingleLanguage', 'CoreCountrySpecific')
if ($singleLanguage -and -not $state.MuiInstalled) {
    Write-Warning "Edition $($os.EditionID) cannot add a display language; only Korean input will be applied"
}

# Input first: per-user, no admin rights, and useful even if the pack
# install below has to be skipped.
if (-not $state.InputDone) {
    $list = Get-WinUserLanguageList
    $korean = $list | Where-Object { Test-KoreanTag $_.LanguageTag } | Select-Object -First 1
    if ($korean) {
        $korean.InputMethodTips.Clear()
        $korean.InputMethodTips.Add($koreanTip)
    } else {
        $list.Add($koreanTag)
    }
    Set-WinUserLanguageList $list -Force
    Write-Host 'Korean added to the user language list (input)'
    $state = Get-LanguageState
}

if (-not $state.MuiInstalled -and -not $singleLanguage) {
    if (-not $isAdmin) {
        Skip-Step 'Korean language pack is not installed and administrator rights are required to install it'
        return
    }
    if (Get-Command Install-Language -ErrorAction SilentlyContinue) {
        Invoke-WithHeartbeat -Label 'Installing Korean language pack' -ScriptBlock {
            Install-Language -Language 'ko-KR' -ErrorAction Stop
        }
    } else {
        # Older Windows 10 without LanguagePackManagement: basic typing
        # capability only; the full display pack may still need Settings.
        Invoke-WithHeartbeat -Label 'Installing Korean basic language capability' -ScriptBlock {
            Add-WindowsCapability -Online -Name 'Language.Basic~~~ko-KR~0.0.1.0' -ErrorAction Stop |
                Out-String
        }
    }
    $state = Get-LanguageState
}

if ($state.MuiInstalled -and -not $state.DisplayDone) {
    Set-WinUILanguageOverride -Language $koreanTag
    Write-Host 'Display language set to Korean (sign out and sign in to apply)'
    $state = Get-LanguageState
}

Write-Host "Language state after setup: override '$($state.Override)', user languages [$($state.Tags -join ', ')], Korean pack installed: $($state.MuiInstalled)"
if (-not $state.InputDone) {
    throw 'Korean input was not added to the user language list'
}
if (-not $state.DisplayDone) {
    if ($singleLanguage) {
        Write-Warning 'Display language left unchanged on this edition; Korean input is ready'
        $global:SetupStepSkipped = $true
        return
    }
    if (-not $state.MuiInstalled) {
        Write-Warning 'Korean display pack is still not installed; add Korean in Settings > Time & language to finish'
        $global:SetupStepSkipped = $true
        return
    }
    throw 'Display language did not reach the target state'
}
Write-Host 'Korean language setup done (sign out and sign in if the display language changed)'
