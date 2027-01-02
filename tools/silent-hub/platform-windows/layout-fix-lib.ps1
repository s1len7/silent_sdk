# Shared PowerToys Workspaces layout-fix helpers.
# The tray (tray-status.ps1 Invoke-LayoutFix) and the manual layout-fix.ps1
# entry point both dot-source this file so the CLI lookup, saved workspace
# parsing, window rect correction and exit-code wording stay in one place.
# Dot-sourcing defines functions only (no side effects, no Add-Type compile).

function Get-LayoutFixCliPath {
    $candidates = @()
    if ($env:ProgramFiles) {
        $candidates += (Join-Path $env:ProgramFiles 'PowerToys\PowerToys.WorkspacesCLI.exe')
        $candidates += (Join-Path $env:ProgramFiles 'PowerToys\bin\PowerToys.Workspaces.CLI.exe')
    }
    if ($env:LOCALAPPDATA) {
        $candidates += (Join-Path $env:LOCALAPPDATA 'PowerToys\PowerToys.WorkspacesCLI.exe')
        $candidates += (Join-Path $env:LOCALAPPDATA 'PowerToys\bin\PowerToys.Workspaces.CLI.exe')
    }
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    return $null
}

function Get-LayoutFixWorkspaceFile {
    if (-not $env:LOCALAPPDATA) { return $null }
    return (Join-Path $env:LOCALAPPDATA 'Microsoft\PowerToys\Workspaces\workspaces.json')
}

function Get-LayoutFixWorkspace {
    param([string]$Workspace = 'work-set')
    $wsFile = Get-LayoutFixWorkspaceFile
    if (-not $wsFile -or -not (Test-Path -LiteralPath $wsFile)) { return $null }
    $data = Get-Content -LiteralPath $wsFile -Raw -Encoding UTF8 | ConvertFrom-Json
    return ($data.workspaces | Where-Object { $_.name -eq $Workspace } | Select-Object -First 1)
}

function Initialize-LayoutFixApi {
    # Define the user32 declarations once per process (the tray precompiles
    # them at startup so the first click pays no Add-Type compile cost).
    if (-not ('LayoutFixWin' -as [type])) {
        Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class LayoutFixWin {
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int w, int ht, uint flags);
  [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr h);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L,T,R,B; }
}
"@
    }
}

function Sync-LayoutFixWindow {
    # Re-apply each saved rect after the Workspaces launch. Moving from a 100%
    # monitor to the 175% monitor makes Windows rescale the window size (x1.75)
    # after Workspaces sets it, so the size is corrected here after the move.
    # The saved workspace file and process list are read fresh after the CLI
    # exits (no caching) so a just-changed window is measured as it is now.
    # After correcting, re-read the rect a bounded number of times and correct
    # again if a delayed DPI rescale moved it back, counting recorrected.
    param(
        [string]$Workspace = 'work-set',
        [int]$MaxRecheckRounds = 2,
        [int]$RecheckDelayMs = 60
    )
    $result = [pscustomobject]@{
        WorkspaceFound = $false
        Checked = 0
        Corrected = 0
        Skipped = 0
        Missing = 0
        Recorrected = 0
        Errors = @()
    }
    try {
        $set = Get-LayoutFixWorkspace -Workspace $Workspace
    } catch {
        $result.Errors += $_.Exception.Message
        return $result
    }
    if ($null -eq $set) { return $result }
    $result.WorkspaceFound = $true
    Initialize-LayoutFixApi
    $targets = @()
    foreach ($app in @($set.applications)) {
        if ($app.maximized) { $result.Skipped++; continue }
        $exe = [IO.Path]::GetFileNameWithoutExtension([string]$app.'application-path')
        if (-not $exe) { $result.Skipped++; continue }
        $result.Checked++
        try {
            $proc = Get-Process -Name $exe -ErrorAction SilentlyContinue |
                Where-Object { $_.MainWindowHandle -ne [IntPtr]::Zero } | Select-Object -First 1
            if (-not $proc) { $result.Missing++; continue }
            $h = $proc.MainWindowHandle
            if ([LayoutFixWin]::IsZoomed($h)) { $result.Skipped++; continue }
            $rect = New-Object LayoutFixWin+RECT
            [void][LayoutFixWin]::GetWindowRect($h, [ref]$rect)
            $tw = [int]$app.position.width; $th = [int]$app.position.height
            $tx = [int]$app.position.X; $ty = [int]$app.position.Y
            if (($rect.R - $rect.L) -ne $tw -or ($rect.B - $rect.T) -ne $th -or $rect.L -ne $tx -or $rect.T -ne $ty) {
                # SWP_NOZORDER 0x0004 | SWP_NOACTIVATE 0x0010
                [void][LayoutFixWin]::SetWindowPos($h, [IntPtr]::Zero, $tx, $ty, $tw, $th, 0x0014)
                $result.Corrected++
                $targets += [pscustomobject]@{ Handle = $h; X = $tx; Y = $ty; Width = $tw; Height = $th }
            }
        } catch {
            $result.Errors += "$exe`: $($_.Exception.Message)"
        }
    }
    if ($targets.Count -eq 0) { return $result }
    # Windows can rescale asynchronously when a window crosses a DPI boundary.
    for ($round = 1; $round -le $MaxRecheckRounds; $round++) {
        Start-Sleep -Milliseconds $RecheckDelayMs
        $movedAgain = $false
        foreach ($target in $targets) {
            try {
                if ([LayoutFixWin]::IsZoomed($target.Handle)) { continue }
                $rect = New-Object LayoutFixWin+RECT
                [void][LayoutFixWin]::GetWindowRect($target.Handle, [ref]$rect)
                if (($rect.R - $rect.L) -ne $target.Width -or ($rect.B - $rect.T) -ne $target.Height -or $rect.L -ne $target.X -or $rect.T -ne $target.Y) {
                    [void][LayoutFixWin]::SetWindowPos($target.Handle, [IntPtr]::Zero, $target.X, $target.Y, $target.Width, $target.Height, 0x0014)
                    $result.Recorrected++
                    $movedAgain = $true
                }
            } catch {
                $result.Errors += "recheck: $($_.Exception.Message)"
            }
        }
        if (-not $movedAgain) { break }
    }
    return $result
}

function Get-LayoutFixOutcome {
    # PowerToys Workspaces CLI exit codes documented upstream (v0.103+):
    # 0 ok, 2 bad arguments, 3 missing workspace, 4 ambiguous name,
    # 6 disabled by user/policy or unavailable, 9 timeout/unknown outcome,
    # 10 one or more apps failed/skipped/unconfirmed, 12 canceled.
    # Any other code is treated as a generic failure (never ignore the exit code).
    param([int]$ExitCode)
    switch ($ExitCode) {
        0 { return [pscustomobject]@{ Ok = $true; TipIcon = 'Info'; Text = '레이아웃을 바로잡았습니다.' } }
        2 { return [pscustomobject]@{ Ok = $false; TipIcon = 'Warning'; Text = '레이아웃 실행 인자가 올바르지 않습니다 (코드 2).' } }
        3 { return [pscustomobject]@{ Ok = $false; TipIcon = 'Warning'; Text = 'PowerToys 작업 세트를 찾지 못했습니다 (코드 3).' } }
        4 { return [pscustomobject]@{ Ok = $false; TipIcon = 'Warning'; Text = '같은 이름의 PowerToys 작업 세트가 여러 개입니다 (코드 4).' } }
        6 { return [pscustomobject]@{ Ok = $false; TipIcon = 'Warning'; Text = 'PowerToys Workspaces가 꺼져 있거나 사용할 수 없습니다 (코드 6).' } }
        9 { return [pscustomobject]@{ Ok = $false; TipIcon = 'Warning'; Text = '레이아웃 정렬 시간이 초과됐거나 결과를 확인하지 못했습니다 (코드 9). 자동으로 다시 실행하지 말고 창 상태를 확인해 주세요.' } }
        10 { return [pscustomobject]@{ Ok = $false; TipIcon = 'Warning'; Text = '일부 창만 제자리에 놓였습니다 (코드 10). PowerToys 작업 세트와 실행 중인 앱을 확인해 주세요.' } }
        12 { return [pscustomobject]@{ Ok = $false; TipIcon = 'Warning'; Text = '레이아웃 정렬이 취소되었습니다 (코드 12).' } }
        default { return [pscustomobject]@{ Ok = $false; TipIcon = 'Warning'; Text = "레이아웃 정렬에 실패했습니다 (코드 $ExitCode)." } }
    }
}
