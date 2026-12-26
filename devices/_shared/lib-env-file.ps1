# .env 파일이 없으면 .env.example을 복사해 만드는 공통 함수.
# 반환값: 새로 만들었으면 $true, 이미 있거나 예시 파일이 없으면 $false.
# 복사만 하고 값은 채우지 않는다. 실제 값 입력은 사람이 한다.
function Initialize-EnvFile {
    param(
        [Parameter(Mandatory)][string]$EnvFile,
        [string]$EnvExample
    )
    if (Test-Path -LiteralPath $EnvFile) { return $false }
    if (-not $EnvExample) {
        $EnvExample = Join-Path (Split-Path $EnvFile -Parent) '.env.example'
    }
    if (-not (Test-Path -LiteralPath $EnvExample)) { return $false }
    Copy-Item -LiteralPath $EnvExample -Destination $EnvFile
    return $true
}
