# 저장소 폴더 이름에서 접두어를 뽑는 공통 함수.
# silent_sdk -> silent, leet 변환 시 s1len7 (.env.example 플레이스홀더 교체용)
function Get-SdkPrefix {
    param([string]$Path)
    $parts = $Path -split '[\\/_]' | Where-Object { $_ }
    return $parts[-2]
}

function ConvertTo-LeetPrefix {
    param([string]$Text)
    return $Text.Replace('i', '1').Replace('t', '7')
}

function Get-LeetSdkPrefix {
    param([string]$Path)
    return ConvertTo-LeetPrefix (Get-SdkPrefix $Path)
}
