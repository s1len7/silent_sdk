# reverse-api-engineer 실행 래퍼: 데이터 폴더를 저장소 밖 기본 위치
# (~/.reverse-api)로 고정해서 실행한다. 기록(HAR)과 생성 클라이언트
# .env에 쿠키·토큰이 평문으로 남으므로, RAE_HOME이 저장소 안을 가리키는
# 상태로 실행되는 것을 막는 것이 목적이다.
# 사용법: .\rae.ps1 agent --headless -u <url> -p "<원하는 것>"

$ErrorActionPreference = 'Stop'

$env:RAE_HOME = Join-Path $env:USERPROFILE '.reverse-api'

# uv tool 명령은 ~/.local/bin에 들어간다. PATH에 없으면 세션에만 더한다
$toolBin = "$env:USERPROFILE\.local\bin"
if ((Test-Path $toolBin) -and (($env:Path -split ';') -notcontains $toolBin)) {
    $env:Path = "$toolBin;$env:Path"
}

$rae = (Get-Command reverse-api-engineer.exe -ErrorAction SilentlyContinue).Source
if (-not $rae) {
    Write-Host 'reverse-api-engineer not found. Run devices\desktop\scripts\setup-reverse-api-engineer.ps1 first.'
    exit 1
}

& $rae @args
exit $LASTEXITCODE
