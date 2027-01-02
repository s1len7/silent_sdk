# Explorer 재시작 공통 함수. 레지스트리 설정을 바꾼 셋업 모듈이 쓴다.
# 사용법: . (Join-Path $PSScriptRoot '..\..\..\tools\shared\lib-explorer.ps1'); Restart-Explorer -Module 'setup-...'
function Restart-Explorer {
    [CmdletBinding(SupportsShouldProcess)]
    param([Parameter(Mandatory)][string]$Module)
    if (Get-Process explorer -ErrorAction SilentlyContinue) {
        if (-not $PSCmdlet.ShouldProcess('Explorer', 'Restart')) { return }
        try {
            Stop-Process -Name explorer -Force -ErrorAction Stop
            Start-Process explorer.exe
            Write-LogConsole $Module 'Explorer restarted'
        } catch {
            Write-Warning "Could not restart Explorer: $($_.Exception.Message)"
        }
    } else {
        Write-LogConsole $Module 'Explorer is not running in this session; the setting applies at next sign-in'
    }
}
