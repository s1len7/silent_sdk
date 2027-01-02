---
name: free-model-check
description: 에이전트(OpenClaw, OpenCode 등)에 쓸 AI 모델을 고르거나 바꾸기 전에 사용(`/quota-check`: 무료 모델·에이전트 한도·종료일·도구 호출 가능 여부 읽기 전용 점검). 무료 응답 여부와 도구 호출 지원을 실제 요청으로 시험하고, 공통 규칙의 "AI 모델 선택" 순서로 비교·보고한다.
metadata:
  author: silent
  origin: custom
---

> 작성일: 2026-11-05 · 갱신일: 2027-01-03 · 기준 도구: Windows PowerShell 5.1 / PowerShell 7+(Invoke-RestMethod, 버전 미확인·환경 미설치), Gemini API v1beta, OpenRouter API v1 · 검증 환경: PowerShell 미설치로 이번 갱신은 문서 검토만

# 무료 모델 시험

고르는 기준과 순서는 [device-and-setup.md §2](../../../.silent/rules/device-and-setup.md#2-ai-모델-선택)를 따른다. 모델별 무료 한도·리셋 시각·데이터 학습 약관 현황은 [agent-free-quota-resets.md](../../../docs/architecture/agent-free-quota-resets.md)를 먼저 확인하고, 이 문서는 실제 요청 시험 방법만 담는다.

## 키

- `.env` 값은 직접 정규식으로 파싱하지 말고 `dotenv-secret` 스킬(`scripts/dotenv.ps1` / `dotenv.sh`)로 읽어 요청 헤더로만 넘긴다 (URL·명령 인자에 넣지 않음)
- 대상 키: `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `VAAYA_FREELLM_API_KEY` 등

## Gemini

```powershell
$key = ((Get-Content devices\desktop\.env | Where-Object { $_ -match '^GEMINI_API_KEY=' }) -replace '^GEMINI_API_KEY=','').Trim()
# 모델 목록
(Invoke-RestMethod "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200" -Headers @{ 'x-goog-api-key' = $key }).models.name
# 도구 호출 시험 (functionCall이 오면 통과)
$body = @{
  contents = @(@{ role = 'user'; parts = @(@{ text = 'What time is it in Seoul? Use the tool.' }) })
  tools = @(@{ functionDeclarations = @(@{ name = 'get_time'; description = 'Get the current time in a city'
    parameters = @{ type = 'object'; properties = @{ city = @{ type = 'string' } }; required = @('city') } }) })
} | ConvertTo-Json -Depth 20
Invoke-RestMethod "https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent" -Method Post `
  -Headers @{ 'x-goog-api-key' = $key } -ContentType 'application/json' -Body $body -TimeoutSec 180
```

- 429의 응답 본문(`$_.Exception.Response.GetResponseStream()`)에 `..._free_tier_...` 한도가 보이면 무료 등급 키다. 무료 등급 키로 성공한 요청은 무료다
- 무료 한도는 모델마다 따로이고 태평양 시간 자정에 초기화된다. 숫자는 AI Studio(https://aistudio.google.com/rate-limit)에서만 보인다
- 같은 모델을 2~3번 시험해 응답 시간과 503(과부하)을 함께 본다

## OpenRouter

- 무료 모델(`:free`, `openrouter/free`)은 크레딧 구매 10 미만이면 하루 50회, 분당 20회, UTC 자정 초기화
- 키 상태: `Invoke-RestMethod https://openrouter.ai/api/v1/key -Headers @{ Authorization = "Bearer $key" }` (`is_free_tier`)

## 보고 형식

| 모델 | 무료 | 도구 호출 | 학습/보관 약관 | 응답 시간 | 비고 (429/503, 한도) |
| --- | --- | --- | --- | --- | --- |

- 문서로 확인한 한도·약관과 직접 시험한 결과를 구분해 적는다
- **학습·제3자 판매·무제한 광고 프로파일링 약관**이 있는 모델은 민감 데이터·비공개 코드에 쓰지 않도록 별도 경고한다
- OpenClaw에 적용하면 `openclaw-ops` 스킬의 모델 절차와 `setup-openclaw-gateway.ps1`도 함께 맞춘다

## `/quota-check` — 무료 한도·종료일 점검 (읽기 전용)

무료로 쓰는 모델과 에이전트의 현재 상태를 점검한다.

1. 대상과 정본은 [에이전트 프로파일](../../../docs/architecture/agent-profiles.md)과 이 스킬을 따른다.
2. 항목마다 무료 사용량과 초기화 주기, 성능·도구 호출 가능 여부, 상시 무료인지 종료일이 있는지, 데이터 보관·학습·광고 여부, 계정·카드·키 필요 여부, 속도를 확인한다.
3. 공식 수치가 없으면 `미공개`로 적는다. 이름만으로 모델·제공자·가격을 추정하지 않는다.
4. 보고 형식: 표 한 장 뒤에 종료일이 가까운 순서와 지금 소모할 순서를 한 줄로 붙인다.
