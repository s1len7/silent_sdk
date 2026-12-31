# 화면 하단 캡션 오버레이: 클릭 통과, 포커스 없음, 공유 캡션 상태(tmp/voice-caption.json)를
# 읽어 만료 시각 뒤에 사라진다. 문구·점 색·표시 시간은 core.py의 캡션 계약 한 곳에서 정한다.
param([string]$StatePath = (Join-Path -Path $PSScriptRoot -ChildPath '..\..\..\tmp\voice-caption.json'))
$ErrorActionPreference = 'Stop'

if (-not (Test-Path -LiteralPath $StatePath)) { exit 0 }
try {
    $state = Get-Content -LiteralPath $StatePath -Raw -Encoding UTF8 | ConvertFrom-Json
} catch {
    exit 0
}
$captionText = [string]$state.label
if (-not $captionText) { exit 0 }
$remaining = [double]$state.expires_at - ([DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0)
if ($remaining -le 0) { exit 0 }

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$refs = @([System.Windows.Forms.Form].Assembly.Location, [System.Drawing.Color].Assembly.Location)
Add-Type -ReferencedAssemblies $refs -TypeDefinition @'
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

public class CaptionForm : Form {
    public CaptionForm() {
        FormBorderStyle = FormBorderStyle.None;
        TopMost = true;
        ShowInTaskbar = false;
        AutoSize = true;
        AutoSizeMode = AutoSizeMode.GrowAndShrink;
        StartPosition = FormStartPosition.Manual;
        BackColor = Color.FromArgb(24, 24, 28);
        Opacity = 0.94;
        Padding = new Padding(0, 0, 18, 10);
    }
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams {
        get {
            CreateParams cp = base.CreateParams;
            // NOACTIVATE: 포커스 안 뺏음, TRANSPARENT: 클릭 통과, TOOLWINDOW: 작업표시줄 제외
            cp.ExStyle |= 0x08000000 | 0x00000020 | 0x00000080;
            return cp;
        }
    }
    public void ApplyRoundedRegion(int radius) {
        using (var path = new GraphicsPath()) {
            int w = Width;
            int h = Height;
            path.AddArc(0, 0, radius, radius, 180, 90);
            path.AddArc(w - radius, 0, radius, radius, 270, 90);
            path.AddArc(w - radius, h - radius, radius, radius, 0, 90);
            path.AddArc(0, h - radius, radius, radius, 90, 90);
            path.CloseFigure();
            Region = new Region(path);
        }
    }
}
'@

$form = New-Object -TypeName CaptionForm
$dot = New-Object -TypeName System.Windows.Forms.Label
$dot.Text = [string][char]0x25CF
if ([string]$state.tone -eq 'recording') {
    $dot.ForeColor = [System.Drawing.Color]::FromArgb(255, 48, 48)
} else {
    $dot.ForeColor = [System.Drawing.Color]::FromArgb(96, 255, 144)
}
$dot.Font = New-Object -TypeName System.Drawing.Font -ArgumentList 'Segoe UI', 10
$dot.AutoSize = $true
$dot.Location = New-Object -TypeName System.Drawing.Point -ArgumentList 16, 13

$label = New-Object -TypeName System.Windows.Forms.Label
$label.Text = $captionText
$label.ForeColor = [System.Drawing.Color]::FromArgb(240, 240, 240)
$label.Font = New-Object -TypeName System.Drawing.Font -ArgumentList 'Malgun Gothic', 13, ([System.Drawing.FontStyle]::Bold)
$label.AutoSize = $true
$label.UseMnemonic = $false
$label.Location = New-Object -TypeName System.Drawing.Point -ArgumentList 38, 10

$form.Controls.Add($dot)
$form.Controls.Add($label)

$size = $form.PreferredSize
$screen = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
$locX = [int]($screen.X + ($screen.Width - $size.Width) / 2)
$locY = [int]($screen.Bottom - $size.Height - 64)
$form.Location = New-Object -TypeName System.Drawing.Point -ArgumentList $locX, $locY

$timer = New-Object -TypeName System.Windows.Forms.Timer
$intervalMs = [double]($remaining * 1000.0)
if ($intervalMs -lt 100) { $intervalMs = 100 }
if ($intervalMs -gt 2147483000) { $intervalMs = 2147483000 }
$timer.Interval = [int]$intervalMs
$timer.Add_Tick({
    $script:timer.Stop()
    $script:form.Close()
})

$form.Add_Shown({ $script:form.ApplyRoundedRegion(18) })
$timer.Start()
[System.Windows.Forms.Application]::Run($form)
$timer.Dispose()
$form.Dispose()
