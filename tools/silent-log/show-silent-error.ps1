# 오류를 복붙 가능한 창으로 보여 주고, 에이전트 전달·GitHub 이슈 생성을 지원한다.
# 사용: . show-silent-error.ps1; Show-SilentError -Title 'reason@agent-bridge' -Message $msg -Source 'tools/.../run.ps1'
function Show-SilentError {
    param(
        [Parameter(Mandatory = $true)][string]$Title,
        [Parameter(Mandatory = $true)][string]$Message,
        [string]$Source = '',
        [string]$RestartCommand = ''
    )
    $stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    $body = "[$Title] $stamp`n$Message"
    if ($Source) { $body += "`n출처: $Source" }
    try { Set-Clipboard -Value $body } catch { Write-Verbose $_.Exception.Message }
    # 기본 동작: 에이전트 인박스 기록 + GitHub 이슈 자동 생성 (같은 제목 열린 이슈 있으면 재사용)
    $autoStatus = '자동 전달 중...'
    try {
        $repoRoot0 = Join-Path ([Environment]::GetFolderPath('UserProfile')) 'silent_sdk'
        $dir = Join-Path $repoRoot0 'tmp\agent-inbox'
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
        $file = Join-Path $dir ("error-{0}.md" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
        "# 오류 전달`n`n``````text`n$body`n```````n" | Out-File -FilePath $file -Encoding utf8
        Push-Location $repoRoot0
        $existing = & gh issue list --search "in:title [오류] $Title" --state open --json url --jq '.[0].url' 2>$null
        if ($existing) {
            $autoStatus = "자동 전달됨: 기존 이슈 $existing"
        } else {
            $url = & gh issue create --title "[오류] $Title" --body $body 2>&1 | Select-Object -Last 1
            $autoStatus = "자동 전달됨: $url"
        }
        Pop-Location
    } catch { $autoStatus = "자동 전달 실패: $($_.Exception.Message)" }

    try {
        Add-Type -AssemblyName System.Windows.Forms
        Add-Type -AssemblyName System.Drawing
        $form = New-Object System.Windows.Forms.Form
        $form.Text = $Title
        $form.Size = New-Object System.Drawing.Size(560, 300)
        $form.StartPosition = 'CenterScreen'
        $form.TopMost = $true
        $box = New-Object System.Windows.Forms.TextBox
        $box.Multiline = $true; $box.ReadOnly = $true; $box.ScrollBars = 'Vertical'
        $box.Text = $body
        $box.Dock = 'Top'; $box.Height = 200
        $form.Controls.Add($box)
        $status = New-Object System.Windows.Forms.Label
        $status.Dock = 'Top'; $status.Height = 24
        $status.Text = $autoStatus + ' / 클립보드에 복사됨'
        $form.Controls.Add($status)
        $panel = New-Object System.Windows.Forms.FlowLayoutPanel
        $panel.Dock = 'Bottom'; $panel.Height = 40
        $repoRoot = Join-Path ([Environment]::GetFolderPath('UserProfile')) 'silent_sdk'
        $mkBtn = {
            param($text, $action)
            $b = New-Object System.Windows.Forms.Button
            $b.Text = $text; $b.AutoSize = $true
            $b.Add_Click($action)
            $panel.Controls.Add($b)
        }
        & $mkBtn '복사' { Set-Clipboard -Value $body; $status.Text = '복사됨' }.GetNewClosure()
        & $mkBtn '에이전트에게 전달' {
            try {
                $dir = Join-Path $repoRoot 'tmp\agent-inbox'
                New-Item -ItemType Directory -Force -Path $dir | Out-Null
                $file = Join-Path $dir ("error-{0}.md" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
                "# 오류 전달`n`n``````text`n$body`n```````n" | Out-File -FilePath $file -Encoding utf8
                $status.Text = "전달됨: $file"
            } catch { $status.Text = "전달 실패: $($_.Exception.Message)" }
        }.GetNewClosure()
        & $mkBtn 'GitHub 이슈 생성' {
            try {
                Push-Location $repoRoot
                $url = & gh issue create --title "[오류] $Title" --body $body 2>&1 | Select-Object -Last 1
                Pop-Location
                $status.Text = "이슈: $url"
            } catch { $status.Text = "이슈 생성 실패: $($_.Exception.Message)" }
        }.GetNewClosure()
        if ($RestartCommand) {
            & $mkBtn '재시작' {
                try {
                    Start-Process conhost.exe -ArgumentList '--headless','powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-WindowStyle','Hidden','-Command',$RestartCommand
                    $status.Text = '재시작 실행됨'
                    $form.Close()
                } catch { $status.Text = "재시작 실패: $($_.Exception.Message)" }
            }.GetNewClosure()
        }
        & $mkBtn '닫기' { $form.Close() }.GetNewClosure()
        $form.Controls.Add($panel)
        [void]$form.ShowDialog()
    } catch {
        Write-Host $body
    }
}
