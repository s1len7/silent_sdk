# 화면 하단 캡션 오버레이: 클릭 통과, 포커스 없음, 몇 초 뒤 사라진다.
param([string]$Text = "작업 중", [int]$Seconds = 3)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$form = New-Object System.Windows.Forms.Form
$form.FormBorderStyle = 'None'
$form.TopMost = $true
$form.ShowInTaskbar = $false
$form.BackColor = [System.Drawing.Color]::FromArgb(24, 24, 28)
$form.Opacity = 0.94
$dot = New-Object System.Windows.Forms.Label
$dot.Text = "●"
if ($Text -match '녹음 중') { $dot.ForeColor = [System.Drawing.Color]::FromArgb(255, 48, 48) }
else { $dot.ForeColor = [System.Drawing.Color]::FromArgb(96, 255, 144) }
$dot.Font = New-Object System.Drawing.Font('Segoe UI', 10)
$dot.AutoSize = $true
$dot.Location = New-Object System.Drawing.Point(16, 13)
$label = New-Object System.Windows.Forms.Label
$label.Text = $Text
$label.ForeColor = [System.Drawing.Color]::FromArgb(240, 240, 240)
$label.Font = New-Object System.Drawing.Font('Malgun Gothic', 13, [System.Drawing.FontStyle]::Bold)
$label.AutoSize = $true
$label.UseMnemonic = $false
$label.Location = New-Object System.Drawing.Point(38, 10)
$form.Controls.Add($dot)
$form.Controls.Add($label)
$form.AutoSize = $true
$form.AutoSizeMode = 'GrowAndShrink'
$form.Padding = New-Object System.Windows.Forms.Padding(0, 0, 18, 10)
$screen = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
$form.StartPosition = 'Manual'
$form.Location = New-Object System.Drawing.Point(
    ($screen.X + ($screen.Width - $form.Width) / 2),
    ($screen.Bottom - $form.Height - 64))
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class CaptionWin32 {
  [DllImport("user32.dll")] public static extern int GetWindowLong(IntPtr h, int i);
  [DllImport("user32.dll")] public static extern int SetWindowLong(IntPtr h, int i, int v);
}
"@
$form.Add_Shown({
    $path = New-Object System.Drawing.Drawing2D.GraphicsPath
    $r = 18; $w = $form.Width; $h = $form.Height
    $path.AddArc(0, 0, $r, $r, 180, 90); $path.AddArc($w - $r, 0, $r, $r, 270, 90)
    $path.AddArc($w - $r, $h - $r, $r, $r, 0, 90); $path.AddArc(0, $h - $r, $r, $r, 90, 90)
    $path.CloseFigure()
    $form.Region = New-Object System.Drawing.Region($path)
    $style = [CaptionWin32]::GetWindowLong($form.Handle, -20)
    [CaptionWin32]::SetWindowLong($form.Handle, -20, $style -bor 0x80000 -bor 0x20 -bor 0x08000000) | Out-Null
})
$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = $Seconds * 1000
$timer.Add_Tick({ $timer.Stop(); $form.Hide(); [System.Windows.Forms.Application]::ExitThread() })
$timer.Start()
[System.Windows.Forms.Application]::Run($form)
