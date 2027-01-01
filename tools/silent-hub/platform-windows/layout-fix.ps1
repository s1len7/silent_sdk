# Layout fix: launch the PowerToys workspace once (moves windows), then
# adjust each window to its saved rect. Moving from a 100% monitor to the
# 175% monitor makes Windows rescale the window size (x1.75) after
# Workspaces sets it, so the size is corrected here after the move.
param([string]$Workspace = 'work-set')
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'

$cli = "$env:ProgramFiles\PowerToys\PowerToys.WorkspacesCLI.exe"
& $cli launch --name $Workspace --timeout 60 | Out-Null

$wsFile = "$env:LOCALAPPDATA\Microsoft\PowerToys\Workspaces\workspaces.json"
$ws = Get-Content $wsFile -Raw -Encoding UTF8 | ConvertFrom-Json
$set = $ws.workspaces | Where-Object { $_.name -eq $Workspace } | Select-Object -First 1
if (-not $set) { return }

Add-Type @"
using System; using System.Runtime.InteropServices;
public class LayoutFixWin {
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int w, int ht, uint flags);
  [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr h);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L,T,R,B; }
}
"@

foreach ($app in $set.applications) {
    if ($app.maximized) { continue }
    $exe = [IO.Path]::GetFileNameWithoutExtension([string]$app.'application-path')
    if (-not $exe) { continue }
    $proc = Get-Process -Name $exe -ErrorAction SilentlyContinue |
        Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
    if (-not $proc) { continue }
    $h = $proc.MainWindowHandle
    if ([LayoutFixWin]::IsZoomed($h)) { continue }
    $r = New-Object LayoutFixWin+RECT
    [void][LayoutFixWin]::GetWindowRect($h, [ref]$r)
    $tw = [int]$app.position.width; $th = [int]$app.position.height
    $tx = [int]$app.position.X; $ty = [int]$app.position.Y
    if (($r.R - $r.L) -ne $tw -or ($r.B - $r.T) -ne $th -or $r.L -ne $tx -or $r.T -ne $ty) {
        # SWP_NOZORDER 0x0004 | SWP_NOACTIVATE 0x0010
        [void][LayoutFixWin]::SetWindowPos($h, [IntPtr]::Zero, $tx, $ty, $tw, $th, 0x0014)
    }
}
