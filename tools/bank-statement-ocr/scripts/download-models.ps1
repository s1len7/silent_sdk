# tools/bank-statement-ocr/scripts/download-models.ps1
# RapidOCR PP-OCRv5 한국어 인식 모델 + 사전, Tesseract tessdata_best 다운로드
# 출처:
#   - https://github.com/RapidAI/RapidOCR (default_models.yaml)
#   - https://github.com/tesseract-ocr/tessdata_best

param(
    [string]$OutputDir = "models"
)

$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$projectRoot = Join-Path $scriptDir ".."
$outputDir = Join-Path $projectRoot $OutputDir
$tessdataDir = Join-Path $outputDir "tessdata"
. (Join-Path (Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $scriptDir))) 'tools\silent-log\silent-log.ps1')

if (-not (Test-Path $outputDir)) {
    New-Item -ItemType Directory -Path $outputDir | Out-Null
}
if (-not (Test-Path $tessdataDir)) {
    New-Item -ItemType Directory -Path $tessdataDir | Out-Null
}

$models = @(
    # RapidOCR PP-OCRv5 한국어 인식 모델 (SHA256 검증)
    @{
        url    = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec/korean_PP-OCRv5_rec_mobile.onnx"
        out    = "$outputDir/korean_PP-OCRv5_rec_mobile.onnx"
        sha256 = "cd6e2ea50f6943ca7271eb8c56a877a5a90720b7047fe9c41a2e541a25773c9b"
    }
    # RapidOCR PP-OCRv5 한국어 사전 (해시 미제공)
    @{
        url    = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/paddle/PP-OCRv5/rec/korean_PP-OCRv5_rec_mobile/ppocrv5_korean_dict.txt"
        out    = "$outputDir/ppocrv5_korean_dict.txt"
        sha256 = $null
    }
    # Tesseract tessdata_best (해시 미제공)
    @{
        url    = "https://github.com/tesseract-ocr/tessdata_best/raw/main/kor.traineddata"
        out    = "$tessdataDir/kor.traineddata"
        sha256 = $null
    }
    @{
        url    = "https://github.com/tesseract-ocr/tessdata_best/raw/main/eng.traineddata"
        out    = "$tessdataDir/eng.traineddata"
        sha256 = $null
    }
    @{
        url    = "https://github.com/tesseract-ocr/tessdata_best/raw/main/osd.traineddata"
        out    = "$tessdataDir/osd.traineddata"
        sha256 = $null
    }
)

foreach ($m in $models) {
    $name = Split-Path -Leaf $m.out

    if (Test-Path $m.out) {
        if ($m.sha256) {
            $actual = (Get-FileHash $m.out -Algorithm SHA256).Hash
            if ($actual -eq $m.sha256) {
                Write-LogConsole 'bank-statement-ocr' "SKIP (verified): $name"
                continue
            }
            Write-Warning "SHA256 mismatch, re-downloading: $name"
            Remove-Item $m.out -Force
        } else {
            Write-LogConsole 'bank-statement-ocr' "SKIP (exists): $name"
            continue
        }
    }

    Write-LogConsole 'bank-statement-ocr' "downloading: $name"
    Invoke-WebRequest -Uri $m.url -OutFile $m.out -TimeoutSec 600

    if ($m.sha256) {
        $actual = (Get-FileHash $m.out -Algorithm SHA256).Hash
        if ($actual -ne $m.sha256) {
            throw "SHA256 mismatch for ${name}: expected=$($m.sha256) actual=$actual"
        }
        Write-LogConsole 'bank-statement-ocr' "verified SHA256: $name"
    } else {
        Write-LogConsole 'bank-statement-ocr' "downloaded: $name"
    }
}

Write-LogConsole 'bank-statement-ocr' "all models downloaded to: $outputDir"
