$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing

$base = "C:\Users\silent\silent_sdk\tmp\real_200dpi"

function Load-Bitmap {
    param([string]$Path)
    return [System.Drawing.Image]::FromFile($Path)
}

function Get-DarkPixelRatio {
    param([System.Drawing.Bitmap]$Bmp, [int]$Threshold = 128)
    $dark = 0
    $total = $Bmp.Width * $Bmp.Height
    for ($y = 0; $y -lt $Bmp.Height; $y++) {
        for ($x = 0; $x -lt $Bmp.Width; $x++) {
            $c = $Bmp.GetPixel($x, $y)
            $gray = [int]($c.R * 0.299 + $c.G * 0.587 + $c.B * 0.114)
            if ($gray -lt $Threshold) { $dark++ }
        }
    }
    return [double]$dark / $total
}

function Detect-GridLines {
    param([System.Drawing.Bitmap]$Bmp, [int]$Threshold = 100)
    $width = $Bmp.Width
    $height = $Bmp.Height
    
    $colCounts = New-Object int[] $width
    $rowCounts = New-Object int[] $height
    
    for ($y = 0; $y -lt $height; $y++) {
        for ($x = 0; $x -lt $width; $x++) {
            $c = $Bmp.GetPixel($x, $y)
            $gray = [int]($c.R * 0.299 + $c.G * 0.587 + $c.B * 0.114)
            if ($gray -lt $Threshold) {
                $colCounts[$x]++
                $rowCounts[$y]++
            }
        }
    }
    
    $colThreshold = [int]($height * 0.3)
    $rowThreshold = [int]($width * 0.3)
    
    $gridCols = @()
    $gridRows = @()
    
    for ($x = 0; $x -lt $width; $x++) {
        if ($colCounts[$x] -ge $colThreshold) { $gridCols += $x }
    }
    for ($y = 0; $y -lt $height; $y++) {
        if ($rowCounts[$y] -ge $rowThreshold) { $gridRows += $y }
    }
    
    return @{ colCount = $gridCols.Count; rowCount = $gridRows.Count }
}

function Estimate-Tilt {
    param([System.Drawing.Bitmap]$Bmp, [int]$Threshold = 100)
    $width = $Bmp.Width
    $height = $Bmp.Height
    
    $topDarkX = @()
    $bottomDarkX = @()
    
    $topZone = [int]($height * 0.05)
    $bottomZoneStart = [int]($height * 0.95)
    
    for ($x = 0; $x -lt $width; $x++) {
        for ($y = 0; $y -lt $topZone; $y++) {
            $c = $Bmp.GetPixel($x, $y)
            $gray = [int]($c.R * 0.299 + $c.G * 0.587 + $c.B * 0.114)
            if ($gray -lt $Threshold) { $topDarkX += $x; break }
        }
        for ($y = $bottomZoneStart; $y -lt $height; $y++) {
            $c = $Bmp.GetPixel($x, $y)
            $gray = [int]($c.R * 0.299 + $c.G * 0.587 + $c.B * 0.114)
            if ($gray -lt $Threshold) { $bottomDarkX += $x; break }
        }
    }
    
    if ($topDarkX.Count -eq 0 -or $bottomDarkX.Count -eq 0) {
        return @{ angle = "N/A" }
    }
    
    $topMid = ($topDarkX | Measure-Object -Average).Average
    $bottomMid = ($bottomDarkX | Measure-Object -Average).Average
    
    $dx = $bottomMid - $topMid
    $dy = $height
    $angleRad = [Math]::Atan($dx / $dy)
    $angleDeg = $angleRad * 180 / [Math]::PI
    
    return @{ angle = [Math]::Round($angleDeg, 2) }
}

$folders = Get-ChildItem $base | Sort-Object Name
foreach ($folder in $folders) {
    Write-Host ("=== Folder: " + $folder.Name + " ===")
    $files = Get-ChildItem $folder.FullName -Filter *.jpg | Sort-Object Name
    foreach ($file in $files) {
        try {
            $bmp = Load-Bitmap $file.FullName
            $darkRatio = Get-DarkPixelRatio $bmp
            $grid = Detect-GridLines $bmp
            $tilt = Estimate-Tilt $bmp
            
            Write-Host ("  {0}: {1}x{2}, darkRatio={3:P2}, gridCols={4}, gridRows={5}, tilt={6} deg" -f `
                $file.Name, $bmp.Width, $bmp.Height, $darkRatio, $grid.colCount, $grid.rowCount, $tilt.angle)
            
            $bmp.Dispose()
        } catch {
            Write-Host ("  ERROR " + $file.Name + ": " + $_.Exception.Message)
        }
    }
    Write-Host ""
}