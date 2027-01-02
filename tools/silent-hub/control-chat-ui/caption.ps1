# 화면 하단 캡션 오버레이: 클릭 통과, 포커스 없음, 공유 캡션 상태(tmp/voice-caption.json)를
# 감시하며 문구·점 색을 갱신하고 만료 시각 뒤에 숨는다. 문구·점 색·표시 시간은 core_voice.py의
# 캡션 계약 한 곳에서 정한다. 이 프로세스는 캡션을 표시하는 동안 계속 재사용되므로
# 캡션마다 PowerShell을 다시 띄우지 않는다. 부모(ParentPid)가 끝나면 함께 종료한다.
param(
    [string]$StatePath = (Join-Path -Path $PSScriptRoot -ChildPath '..\..\..\tmp\voice-caption.json'),
    [int]$ParentPid = 0
)
$ErrorActionPreference = 'Stop'
$parentId = $ParentPid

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

$heartbeatPath = Join-Path (Split-Path -Path $StatePath -Parent) 'voice-caption.pid'
$pollMs = 150
$lingerMs = 30000

$form = New-Object -TypeName CaptionForm
$dot = New-Object -TypeName System.Windows.Forms.Label
$dot.Text = [string][char]0x25CF
$dot.ForeColor = [System.Drawing.Color]::FromArgb(96, 255, 144)
$dot.Font = New-Object -TypeName System.Drawing.Font -ArgumentList 'Segoe UI', 10
$dot.AutoSize = $true
$dot.Location = New-Object -TypeName System.Drawing.Point -ArgumentList 16, 13

$label = New-Object -TypeName System.Windows.Forms.Label
$label.ForeColor = [System.Drawing.Color]::FromArgb(240, 240, 240)
$label.Font = New-Object -TypeName System.Drawing.Font -ArgumentList 'Malgun Gothic', 13, ([System.Drawing.FontStyle]::Bold)
$label.AutoSize = $true
$label.UseMnemonic = $false
$label.Location = New-Object -TypeName System.Drawing.Point -ArgumentList 38, 10

$form.Controls.Add($dot)
$form.Controls.Add($label)

$script:cachedRaw = $null
$script:expiresAt = 0.0
$script:visible = $false
$script:lastCheck = [DateTime]::MinValue
$script:lastActive = [DateTime]::UtcNow
$script:timer = New-Object -TypeName System.Windows.Forms.Timer
$script:context = New-Object -TypeName System.Windows.Forms.ApplicationContext

function Show-CaptionOverlay {
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0
    if (([DateTime]::UtcNow - $script:lastCheck).TotalMilliseconds -ge 1000) {
        $script:lastCheck = [DateTime]::UtcNow
        if ($parentId -gt 0) {
            try {
                $null = Get-Process -Id $parentId -ErrorAction Stop
            } catch {
                $script:timer.Stop()
                $script:context.ThreadExit()
                return
            }
        } elseif (-not $script:visible -and (([DateTime]::UtcNow - $script:lastActive).TotalMilliseconds -ge $lingerMs)) {
            $script:timer.Stop()
            $script:context.ThreadExit()
            return
        }
        try {
            if (Test-Path -LiteralPath $heartbeatPath) {
                [System.IO.File]::SetLastWriteTimeUtc($heartbeatPath, [DateTime]::UtcNow)
            }
        } catch {
            Write-Verbose "caption heartbeat failed: $($_.Exception.Message)"
        }
    }
    $raw = $null
    try {
        if (Test-Path -LiteralPath $StatePath) {
            $raw = [System.IO.File]::ReadAllText($StatePath, [System.Text.Encoding]::UTF8)
        }
    } catch {
        $raw = $script:cachedRaw
    }
    if ($raw -ne $script:cachedRaw) {
        $script:cachedRaw = $raw
        $state = $null
        if ($raw) {
            try {
                $state = $raw | ConvertFrom-Json
            } catch {
                $state = $null
            }
        }
        $text = ''
        $tone = ''
        $expires = 0.0
        if ($state) {
            $text = [string]$state.label
            $tone = [string]$state.tone
            try {
                $expires = [double]$state.expires_at
            } catch {
                $expires = 0.0
            }
        }
        $script:expiresAt = $expires
        if ($text -and $expires -gt $now) {
            $label.Text = $text
            if ($tone -eq 'recording') {
                $dot.ForeColor = [System.Drawing.Color]::FromArgb(255, 48, 48)
            } else {
                $dot.ForeColor = [System.Drawing.Color]::FromArgb(96, 255, 144)
            }
            $null = $form.Handle
            $form.PerformLayout()
            $size = $form.PreferredSize
            $screen = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
            $locX = [int]($screen.X + ($screen.Width - $size.Width) / 2)
            $locY = [int]($screen.Bottom - $size.Height - 64)
            $form.Location = New-Object -TypeName System.Drawing.Point -ArgumentList $locX, $locY
            $form.ApplyRoundedRegion(18)
            if (-not $script:visible) {
                $form.Show()
                $script:visible = $true
            }
            $script:lastActive = [DateTime]::UtcNow
        } else {
            if ($script:visible) {
                $form.Hide()
                $script:visible = $false
            }
            $script:lastActive = [DateTime]::UtcNow
        }
    } elseif ($script:visible -and $script:expiresAt -le $now) {
        $form.Hide()
        $script:visible = $false
        $script:lastActive = [DateTime]::UtcNow
    }
}

$script:timer.Interval = $pollMs
$script:timer.Add_Tick({ Show-CaptionOverlay })
$script:timer.Start()
Show-CaptionOverlay
[System.Windows.Forms.Application]::Run($script:context)
$script:timer.Stop()
$script:timer.Dispose()
$form.Dispose()
