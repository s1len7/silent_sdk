# 공용 Python 인터프리터 탐색 헬퍼.
# Windows에서 bare `python`/`python3`는 Microsoft Store 앱 실행 별칭
# (%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe)을 가리켜
# "Python was not found"로 실패할 수 있다.
# 사용법:
#   . (Join-Path $repoRoot 'devices\_shared\lib-python.ps1')
#   $python = Resolve-PythonExe
#   if (-not $python) { ... }
#   $pyExe = $python.Exe; $pyArgs = @($python.Args)
#   & $pyExe @pyArgs script.py
# 탐색 순서: 활성 .venv -> python.org 설치본(LOCALAPPDATA\Programs\Python,
# ProgramFiles\Python) -> py -3 -> python3 -> python.
# WindowsApps 경로는 실행하지 않고 건너뛰며, 모든 후보는 `-c pass`로 실제
# 실행 가능 여부를 확인한다. -Windowed는 pythonw.exe(콘솔 없는 실행)를 찾는다.

function Test-PythonCandidate {
    param(
        [string]$Exe,
        [string[]]$PrefixArgs = @()
    )
    if (-not $Exe) { return $false }
    if ($Exe -like '*\WindowsApps\*') { return $false }
    if (-not (Test-Path -LiteralPath $Exe)) { return $false }
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Stop'
        & $Exe @PrefixArgs -c 'pass' 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    }
    catch {
        return $false
    }
    finally {
        $ErrorActionPreference = $previousPreference
    }
}

function Resolve-PythonExe {
    [CmdletBinding()]
    param(
        [string]$Root,
        [switch]$Windowed
    )
    $exeName = if ($Windowed) { 'pythonw.exe' } else { 'python.exe' }
    $candidates = New-Object System.Collections.ArrayList

    # 1. 가상환경: 활성 venv, 호출자 저장소 루트, 현재 디렉터리
    $venvRoots = @()
    if ($env:VIRTUAL_ENV) { $venvRoots += $env:VIRTUAL_ENV }
    if ($Root) { $venvRoots += (Join-Path $Root '.venv') }
    $venvRoots += (Join-Path (Get-Location).Path '.venv')
    foreach ($venvRoot in $venvRoots) {
        [void]$candidates.Add(@{ Exe = (Join-Path $venvRoot ("Scripts\" + $exeName)); Args = @() })
    }

    # 2. python.org 설치본 (setup-python.ps1이 PrependPath=0으로 설치하므로
    # PATH에 python이 없는 경우가 많다)
    $installRoots = @()
    if ($env:LOCALAPPDATA) { $installRoots += (Join-Path $env:LOCALAPPDATA 'Programs\Python') }
    if ($env:ProgramFiles) { $installRoots += (Join-Path $env:ProgramFiles 'Python') }
    foreach ($installRoot in $installRoots) {
        $dirs = @(Get-ChildItem -Path $installRoot -Directory -Filter 'Python3*' -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending)
        foreach ($dir in $dirs) {
            [void]$candidates.Add(@{ Exe = (Join-Path $dir.FullName $exeName); Args = @() })
        }
    }

    # 3. py 런처(-3)
    if (-not $Windowed) {
        $pyLauncher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue |
            Where-Object { $_.Source -notlike '*\WindowsApps\*' } |
            Select-Object -First 1
        if ($pyLauncher) {
            [void]$candidates.Add(@{ Exe = $pyLauncher.Source; Args = @('-3') })
        }
    }

    # 4. PATH의 python3 -> python (WindowsApps 별칭 제외)
    $pathNames = if ($Windowed) { @('pythonw') } else { @('python3', 'python') }
    foreach ($name in $pathNames) {
        $command = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue |
            Where-Object { $_.Source -notlike '*\WindowsApps\*' } |
            Select-Object -First 1
        if ($command) {
            [void]$candidates.Add(@{ Exe = $command.Source; Args = @() })
        }
    }

    foreach ($candidate in $candidates) {
        if (Test-PythonCandidate -Exe $candidate.Exe -PrefixArgs $candidate.Args) {
            return [pscustomobject]@{ Exe = $candidate.Exe; Args = @($candidate.Args) }
        }
    }
    return $null
}
