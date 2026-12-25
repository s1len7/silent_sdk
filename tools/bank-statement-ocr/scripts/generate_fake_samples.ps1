# bank-statement-ocr 가짜 샘플 생성 스크립트
# 실제 거래내역 없이 규칙(이중 OCR, 검산, 검수필요)을 시험하기 위한 가짜 5장과 정답을 만든다.
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
. (Join-Path (Split-Path -Parent (Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)))) 'tools\silent-log\silent-log.ps1')

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = Split-Path -Parent (Split-Path -Parent $projectRoot)
$outputRoot = Join-Path $repoRoot "tmp\fake_dataset"
$answerRoot = Join-Path $repoRoot "tmp\fake_answers"

$fakeAccountNo = "110-000-000001"
$fakeDepositor = "홍길동"
$fakeBank = "ㅇㅇ은행"
$fakePeriod = "2026.11.01 ~ 2027.01.10"
$accountFolder = "fake-account"

$pages = @(
    @{ page=1; grid=$true; tilt=0.0; rotate=0; watermark="none"; logo=$false; stamp=$false; lowres=$false; rows=@(
        @{ date="2026.11.01"; desc="입금"; dep="500,000"; wd=$null },
        @{ date="2026.11.03"; desc="카드결제"; dep=$null; wd="12,500" },
        @{ date="2026.11.05"; desc="급여이체"; dep="3,000,000"; wd=$null },
        @{ date="2026.11.07"; desc="ATM출금"; dep=$null; wd="100,000" },
        @{ date="2026.11.10"; desc="자동이체"; dep=$null; wd="55,000" },
        @{ date="2026.11.12"; desc="입금"; dep="200,000"; wd=$null },
        @{ date="2026.11.15"; desc="온라인쇼핑"; dep=$null; wd="89,000" },
        @{ date="2026.11.18"; desc="계좌이체"; dep=$null; wd="200,000" }
    ) },
    @{ page=2; grid=$true; tilt=1.0; rotate=0; watermark="gray"; logo=$false; stamp=$false; lowres=$false; rows=@(
        @{ date="2026.11.20"; desc="0원거래"; dep="0"; wd="0" },
        @{ date="2026.11.22"; desc="관리비"; dep=$null; wd="180,000" },
        @{ date="2026.11.25"; desc="긴 적요 설명입니다`n두 줄로 표시되는 거래내용"; dep=$null; wd="35,000" },
        @{ date="2026.11.27"; desc="환급"; dep="12,340"; wd=$null },
        @{ date="2026.11.28"; desc="출금"; dep=$null; wd="150,000" },
        @{ date="2026.11.29"; desc="통신요금"; dep=$null; wd="66,000" },
        @{ date="2026.11.30"; desc="이자"; dep="450"; wd=$null },
        @{ date="2026.12.01"; desc="입금"; dep="1,000,000"; wd=$null }
    ) },
    @{ page=3; grid=$true; tilt=0.0; rotate=180; watermark="color"; logo=$true; stamp=$true; lowres=$false; rows=@(
        @{ date="2026.12.02"; desc="카드결제"; dep=$null; wd="43,200" },
        @{ date="2026.12.03"; desc="보험료"; dep=$null; wd="120,000" },
        @{ date="2026.12.05"; desc="급여이체"; dep="3,000,000"; wd=$null },
        @{ date="2026.12.06"; desc="식비"; dep=$null; wd="8,500" },
        @{ date="2026.12.08"; desc="교통카드"; dep=$null; wd="30,000" },
        @{ date="2026.12.10"; desc="입금"; dep="250,000"; wd=$null },
        @{ date="2026.12.12"; desc="월세"; dep=$null; wd="600,000" },
        @{ date="2026.12.15"; desc="전기요금"; dep=$null; wd="47,800" }
    ) },
    @{ page=4; grid=$false; tilt=0.0; rotate=0; watermark="none"; logo=$false; stamp=$false; lowres=$false; rows=@(
        @{ date="2026.12.16"; desc="입금"; dep="300,000"; wd=$null },
        @{ date="2026.12.18"; desc="병원진료"; dep=$null; wd="25,000" },
        @{ date="2026.12.20"; desc="온라인쇼핑"; dep=$null; wd="74,900" },
        @{ date="2026.12.22"; desc="적금이체"; dep=$null; wd="500,000" },
        @{ date="2026.12.24"; desc="환급"; dep="15,000"; wd=$null },
        @{ date="2026.12.26"; desc="주유"; dep=$null; wd="70,000" },
        @{ date="2026.12.28"; desc="자동이체"; dep=$null; wd="33,000" },
        @{ date="2026.12.31"; desc="이자"; dep="920"; wd=$null }
    ) },
    @{ page=5; grid=$true; tilt=-2.5; rotate=0; watermark="none"; logo=$false; stamp=$false; lowres=$true; rows=@(
        @{ date="2027.01.02"; desc="입금"; dep="500,000"; wd=$null },
        @{ date="2027.01.03"; desc="카드결제"; dep=$null; wd="28,000" },
        @{ date="2027.01.05"; desc="관리비"; dep=$null; wd="180,000" },
        @{ date="2027.01.06"; desc="급여이체"; dep="3,000,000"; wd=$null },
        @{ date="2027.01.07"; desc="출금"; dep=$null; wd="-50,000" },
        @{ date="2027.01.08"; desc="통신요금"; dep=$null; wd="66,000" },
        @{ date="2027.01.09"; desc="입금"; dep="120,000"; wd=$null },
        @{ date="2027.01.10"; desc="잔액이월"; dep=$null; wd="10,000" }
    ) }
)

function ConvertTo-Number {
    param([string]$Text)
    if ([string]::IsNullOrEmpty($Text)) { return 0 }
    return [int]($Text -replace ',', '')
}

# 잔액은 이전 잔액에서 순서대로 계산한다.
$runningBalance = 1500000
foreach ($pg in $pages) {
    foreach ($row in $pg.rows) {
        $dep = ConvertTo-Number $row.dep
        $wd = [Math]::Abs((ConvertTo-Number $row.wd))
        $runningBalance = $runningBalance + $dep - $wd
        $row.balance = $runningBalance
    }
}

$resolutions = @(
    @{ name="200dpi"; width=1654; height=2339; dpi=200 }
)

foreach ($res in $resolutions) {
    New-Item -ItemType Directory -Path (Join-Path $outputRoot "$($res.name)\$accountFolder") -Force | Out-Null
}
New-Item -ItemType Directory -Path $answerRoot -Force | Out-Null

function Write-Page {
    param(
        [string]$OutputPath,
        [hashtable]$Page,
        [int]$Width,
        [int]$Height
    )

    $bmp = New-Object System.Drawing.Bitmap($Width, $Height)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.Clear([System.Drawing.Color]::White)
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit

    $scale = $Width / 1654.0
    $fontTitle = New-Object System.Drawing.Font("맑은 고딕", [float](30 * $scale), [System.Drawing.FontStyle]::Bold)
    $fontHeader = New-Object System.Drawing.Font("맑은 고딕", [float](18 * $scale), [System.Drawing.FontStyle]::Regular)
    $fontTableHeader = New-Object System.Drawing.Font("맑은 고딕", [float](18 * $scale), [System.Drawing.FontStyle]::Bold)
    $fontTableCell = New-Object System.Drawing.Font("맑은 고딕", [float](18 * $scale), [System.Drawing.FontStyle]::Regular)

    $brushBlack = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::Black)
    $penBlack = New-Object System.Drawing.Pen([System.Drawing.Color]::Black, [float](2 * $scale))
    $penGray = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(80, 80, 80), [float](1.6 * $scale))

    # 페이지 워터마크는 본문 아래에 깔아 글자를 가리지 않게 한다.
    if ($Page.watermark -eq "gray") {
        $wmFont = New-Object System.Drawing.Font("맑은 고딕", [float](70 * $scale), [System.Drawing.FontStyle]::Bold)
        $wmBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(205, 205, 205))
        for ($wy = 300; $wy -lt $Height; $wy += 520) {
            for ($wx = -100; $wx -lt $Width; $wx += 700) {
                $state = $g.Save()
                $g.TranslateTransform($wx + 250 * $scale, $wy)
                $g.RotateTransform(-25)
                $g.DrawString("대외비", $wmFont, $wmBrush, 0, 0)
                $g.Restore($state)
            }
        }
    }
    if ($Page.watermark -eq "color") {
        $wmFont = New-Object System.Drawing.Font("맑은 고딕", [float](48 * $scale), [System.Drawing.FontStyle]::Bold)
        $wmBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(90, 150, 180, 230))
        for ($wy = 260; $wy -lt $Height; $wy += 420) {
            $state = $g.Save()
            $g.TranslateTransform($Width / 2, $wy)
            $g.RotateTransform(-20)
            $g.DrawString("COPY", $wmFont, $wmBrush, -160 * $scale, 0)
            $g.Restore($state)
        }
    }
    if ($Page.logo) {
        $logoPen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(70, 150, 180, 230), [float](10 * $scale))
        $g.DrawEllipse($logoPen, [float]($Width / 2 - 150 * $scale), [float]($Height / 2 - 150 * $scale), [float](300 * $scale), [float](300 * $scale))
        $logoFont = New-Object System.Drawing.Font("맑은 고딕", [float](46 * $scale), [System.Drawing.FontStyle]::Bold)
        $logoBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(75, 150, 180, 230))
        $state = $g.Save()
        $g.TranslateTransform($Width / 2, $Height / 2)
        $g.RotateTransform(-20)
        $g.DrawString("LOGO", $logoFont, $logoBrush, -90 * $scale, -40 * $scale)
        $g.Restore($state)
    }

    # --- 상단 헤더 ---
    $y = [float](70 * $scale)
    $g.DrawString($fakeBank, $fontTitle, $brushBlack, [float](100 * $scale), $y)
    $y += [float](55 * $scale)
    $g.DrawString("계좌번호: $fakeAccountNo", $fontHeader, $brushBlack, [float](100 * $scale), $y)
    $y += [float](32 * $scale)
    $g.DrawString("예금주: $fakeDepositor", $fontHeader, $brushBlack, [float](100 * $scale), $y)
    $y += [float](32 * $scale)
    $g.DrawString("조회기간: $fakePeriod", $fontHeader, $brushBlack, [float](100 * $scale), $y)
    $y += [float](55 * $scale)
    $g.DrawString("페이지 $($Page.page)", $fontHeader, $brushBlack, [float]($Width - 220 * $scale), [float](70 * $scale))

    # --- 표 ---
    $tableX = [float](120 * $scale)
    $colWidths = @(190, 340, 200, 200, 230, 170) | ForEach-Object { [int]($_ * $scale) }
    $colHeaders = @("거래일자", "적요", "입금", "출금", "잔액", "거래점")
    $branchNames = @("강남점", "판교점", "온라인", "역삼점")
    $rowHeight = [int](62 * $scale)
    $twoLineHeight = [int](86 * $scale)
    $withGrid = $Page.grid
    $totalW = ($colWidths | Measure-Object -Sum).Sum
    $tableTop = $y

    if ($withGrid) {
        $g.DrawLine($penBlack, $tableX, $y, $tableX + $totalW, $y)
    }
    $cx = $tableX
    for ($i = 0; $i -lt $colHeaders.Count; $i++) {
        $g.DrawString($colHeaders[$i], $fontTableHeader, $brushBlack, [float]($cx + 12 * $scale), [float]($y + 18 * $scale))
        $cx += $colWidths[$i]
    }
    $y += $rowHeight
    if ($withGrid) {
        $g.DrawLine($penBlack, $tableX, $y, $tableX + $totalW, $y)
    }

    $rowIndex = 0
    foreach ($row in $Page.rows) {
        $rowIndex += 1
        $desc = [string]$row.desc
        $isTwoLine = $desc.Contains("`n")
        $h = if ($isTwoLine) { $twoLineHeight } else { $rowHeight }
        $depText = if ($null -eq $row.dep) { "" } else { [string]$row.dep }
        $wdText = if ($null -eq $row.wd) { "" } else { [string]$row.wd }
        $balText = $row.balance.ToString("N0")
        $branchText = $branchNames[($Page.page + $rowIndex) % $branchNames.Count]
        $values = @($row.date, $desc, $depText, $wdText, $balText, $branchText)
        $cx = $tableX
        for ($i = 0; $i -lt $values.Count; $i++) {
            $g.DrawString($values[$i], $fontTableCell, $brushBlack, [float]($cx + 12 * $scale), [float]($y + 14 * $scale))
            $cx += $colWidths[$i]
        }
        $y += $h
        if ($withGrid) {
            $g.DrawLine($penGray, $tableX, $y, $tableX + $totalW, $y)
        }
    }
    if ($withGrid) {
        # 표 전체(머리글 포함) 테두리와 세로 격자선을 그린다.
        $cx = $tableX
        for ($i = 0; $i -lt $colWidths.Count - 1; $i++) {
            $cx += $colWidths[$i]
            $g.DrawLine($penGray, $cx, $tableTop, $cx, $y)
        }
        $g.DrawLine($penBlack, $tableX, $tableTop, $tableX, $y)
        $g.DrawLine($penBlack, $tableX + $totalW, $tableTop, $tableX + $totalW, $y)
        $g.DrawLine($penBlack, $tableX, $y, $tableX + $totalW, $y)
    }

    # --- 하단 페이지 합계 ---
    $sumDep = 0
    $sumWd = 0
    foreach ($row in $Page.rows) {
        $sumDep += ConvertTo-Number $row.dep
        $sumWd += [Math]::Abs((ConvertTo-Number $row.wd))
    }
    $y += [float](40 * $scale)
    $g.DrawString("페이지 합계", $fontHeader, $brushBlack, [float]($tableX), $y)
    $g.DrawString($sumDep.ToString("N0"), $fontHeader, $brushBlack, [float]($tableX + 470 * $scale), $y)
    $g.DrawString($sumWd.ToString("N0"), $fontHeader, $brushBlack, [float]($tableX + 675 * $scale), $y)

    # --- 표 위 도장 (적요 열 위주로 배치해 금액 열은 가리지 않는다) ---
    if ($Page.stamp) {
        $stampPen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(170, 210, 40, 40), [float](6 * $scale))
        $stampFont = New-Object System.Drawing.Font("맑은 고딕", [float](30 * $scale), [System.Drawing.FontStyle]::Bold)
        $stampBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(170, 210, 40, 40))
        $sx = [float]($tableX + 260 * $scale)
        $sy = [float](760 * $scale)
        $g.DrawEllipse($stampPen, $sx, $sy, [float](190 * $scale), [float](100 * $scale))
        $state = $g.Save()
        $g.TranslateTransform($sx + 95 * $scale, $sy + 50 * $scale)
        $g.RotateTransform(-15)
        $g.DrawString("확인", $stampFont, $stampBrush, [float](-42 * $scale), [float](-28 * $scale))
        $g.Restore($state)
    }

    # 그린 이미지를 별도 비트맵으로 옮겨 기울기·회전·저해상도를 적용한다.
    $g.Dispose()
    $finalBmp = New-Object System.Drawing.Bitmap($bmp)
    $bmp.Dispose()

    if ($Page.lowres) {
        $smallW = [int]($Width * 0.55)
        $smallH = [int]($Height * 0.55)
        $small = New-Object System.Drawing.Bitmap($smallW, $smallH)
        $sg = [System.Drawing.Graphics]::FromImage($small)
        $sg.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $sg.DrawImage($finalBmp, 0, 0, $smallW, $smallH)
        $sg.Dispose()
        $up = New-Object System.Drawing.Bitmap($Width, $Height)
        $ug = [System.Drawing.Graphics]::FromImage($up)
        $ug.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $ug.DrawImage($small, 0, 0, $Width, $Height)
        $ug.Dispose()
        $small.Dispose()
        $finalBmp.Dispose()
        $finalBmp = $up
    }

    $totalRotate = [double]$Page.rotate + [double]$Page.tilt
    if ([Math]::Abs($totalRotate) -gt 0.001) {
        $rotBmp = New-Object System.Drawing.Bitmap($Width, $Height)
        $rg = [System.Drawing.Graphics]::FromImage($rotBmp)
        $rg.Clear([System.Drawing.Color]::White)
        $rg.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $rg.TranslateTransform($Width / 2, $Height / 2)
        $rg.RotateTransform([float]$totalRotate)
        $rg.TranslateTransform(-$Width / 2, -$Height / 2)
        $rg.DrawImage($finalBmp, 0, 0)
        $rg.Dispose()
        $finalBmp.Dispose()
        $finalBmp = $rotBmp
    }

    $finalBmp.Save($OutputPath, [System.Drawing.Imaging.ImageFormat]::Jpeg)
    $finalBmp.Dispose()
}

$answerPages = @()
foreach ($pg in $pages) {
    $res = $resolutions[0]
    $pageNum = $pg.page.ToString("D4")
    $outPath = Join-Path $outputRoot "$($res.name)\$accountFolder\$accountFolder-$pageNum.jpg"
    Write-Page -OutputPath $outPath -Page $pg -Width $res.width -Height $res.height
    Write-LogConsole 'bank-statement-ocr' "generated: $outPath"

    $pageAnswerRows = @()
    $r = 0
    $branchNames = @("강남점", "판교점", "온라인", "역삼점")
    foreach ($row in $pg.rows) {
        $r += 1
        $pageAnswerRows += @{
            row = $r
            date = $row.date
            desc = $row.desc
            deposit = if ($null -eq $row.dep) { $null } else { ConvertTo-Number $row.dep }
            withdrawal = if ($null -eq $row.wd) { $null } else { [Math]::Abs((ConvertTo-Number $row.wd)) }
            balance = $row.balance
            branch = $branchNames[($pg.page + $r) % $branchNames.Count]
        }
    }
    $answerPages += @{
        page = $pg.page
        dpi = $res.dpi
        grid = [bool]$pg.grid
        tiltDeg = $pg.tilt
        rotate = $pg.rotate
        watermark = $pg.watermark
        logo = [bool]$pg.logo
        stamp = [bool]$pg.stamp
        lowres = [bool]$pg.lowres
        rows = $pageAnswerRows
    }
}

$answer = @{
    accountNo = $fakeAccountNo
    depositor = $fakeDepositor
    bank = $fakeBank
    period = $fakePeriod
    dpi = 200
    columns = @("거래일자", "적요", "입금", "출금", "잔액", "거래점")
    pages = $answerPages
}
$answerPath = Join-Path $answerRoot "$accountFolder-answer.json"
$answer | ConvertTo-Json -Depth 10 | Set-Content -Path $answerPath -Encoding UTF8
Write-LogConsole 'bank-statement-ocr' "answer file: $answerPath"

$csvPath = Join-Path $answerRoot "$accountFolder-answer.csv"
$lines = @("페이지,행,거래일자,적요,입금,출금,잔액,거래점")
foreach ($pg in $answerPages) {
    foreach ($row in $pg.rows) {
        $depText = if ($null -eq $row.deposit) { "" } else { $row.deposit }
        $wdText = if ($null -eq $row.withdrawal) { "" } else { $row.withdrawal }
        $lines += "$($pg.page),$($row.row),$($row.date),$($row.desc -replace "`n", ' '),$depText,$wdText,$($row.balance),$($row.branch)"
    }
}
$lines | Set-Content -Path $csvPath -Encoding UTF8
Write-LogConsole 'bank-statement-ocr' "answer csv: $csvPath"
Write-LogConsole 'bank-statement-ocr' 'fake samples generation done'
