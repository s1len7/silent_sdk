# 에이전트별 무료 사용량 한도·재충전(리셋) 시간 정리

- **기준일**: 2026-12-23 (KST)
- **관련 문서**: [agent-auto-resume.md](agent-auto-resume.md) (공용 자동 작업 재개 알고리즘)
- **목적**: 각 에이전트의 무료 티어 소진 후 언제 다시 쓸 수 있는지(KST 기준)를 한곳에 정리해, 자동화·폴링·폴백(fallback) 설계에 활용한다.
- **주의**: 무료 프로모션·한도는 제공사 정책에 따라 예고 없이 바뀔 수 있다. 공식 문서에 명시되지 않은 항목은 **미공개 / 미확인**으로 표기한다.

---

## 1. 한눈에 보기 (KST 기준)

| 에이전트 | 무료 한도 기준 | 리셋(재충전) 주기·시각 (KST) | 스코프 | 확인·조회 방법 | 상태/출처 |
| --- | --- | --- | --- | --- | --- |
| **Pickle** | 일일 사용량 한도 (정확 수치 비공개) | **매일 04:00 KST** (고정) | 계정 | 앱 `My Pickle → 일일 사용량 한도` (리셋 시 혼자 깨어나지 않으며, 04:00 이후 스케줄/5분 폴링으로 재개) | 앱 공식 매뉴얼 |
| **Cline CLI** (무료 모델) | 모델별 일일 무료 한도 (예: `cline-free/*`) | 에러 본문 카운트다운 기준 (`Try again in 23h 59m` 형태, **첫 소진/롤링 또는 일일 기준**) — **고정 KST 시각 공식 미공개** | 계정·모델별 | 429 에러 메시지의 `Try again in ...` 확인 | [Cline Free Models](https://docs.cline.bot/getting-started/free-models), [errors.test.ts](https://github.com/cline/cline/blob/main/sdk/packages/llms/src/providers/errors.test.ts) |
| **DuckChat (`duck.ai`)** | 일일 사용량 (메시지 수 비공개, 모델별 가중) | **매일 09:00 KST** (`00:00 UTC`)* | 계정 / IP | 무료 플랜은 게이지 미제공 (초과 시 안내 문구 확인) | [Duck.ai Usage Limits](https://duckduckgo.com/duckduckgo-help-pages/duckai/usage-limits) |
| **OpenCode (Zen 무료)** | 동적 일일 한도 (용량에 따라 변동, 비공개) | **매일 09:00 KST** (`00:00 UTC`) 추정·일부 IP/버전별 상이 (공식 단일 시각 미공개) | **IP + 일자** (무료 모델 공유) | v2.6.3+ CLI 에러 메시지(`Resets at ...`) 또는 [opencode.ai/console](https://opencode.ai/console) | [opencode#52894](https://github.com/anomalyco/opencode/issues/52894), [opencode#55816](https://github.com/anomalyco/opencode/issues/55816), [opencode#60991](https://github.com/anomalyco/opencode/issues/60991) |
| **Kilo (`:free` / `kilo-auto/free`)** | **시간당 200요청** | **매시 정각 (UTC 매시간 리셋)** — 단, 실제 429에 `Retry-After` 없음 | 로그인 시 계정 / 익명 시 IP (구버전은 IP) | 429 응답 확인 후 최소 프로브 재시도 (대시보드 반영 10~20분 지연) | [Kilo Usage & Billing](https://kilo.ai/docs/gateway/usage-and-billing), [kilocode#15465](https://github.com/Kilo-Org/kilocode/issues/15465) |
| **Kiro CLI** | **월 50 크레딧** (무료 영구 티어) | **매월 1일** (캘린더 월 단위, 이월 없음) | 계정 | Kiro 구독 대시보드 (5분 간격 갱신) | [Kiro Pricing](https://kiro.dev/pricing/), [Kiro Billing](https://kiro.dev/docs/billing/) |
| **Antigravity CLI (`agy`)** | 주간 한도 (수치 비공개, 작업량 비례) | **계정별 첫 사용 시점부터 7일** (고정 요일·시각 없음) | 계정·모델 그룹 (`Gemini` / `Claude+GPT`) | `agy -p "/usage"` 또는 `--output-format json` (`reset_time` UTC 출력) | [Antigravity Plans](https://antigravity.google/docs/plans/) |
| **Gemini CLI** | 무료 API 키 기준 **일 250요청 / 분 10요청** (Flash 전용)† | **태평양 자정** (`17:00 KST` 표준시 / `16:00 KST` 서머타임) | Google Cloud 프로젝트별 | `/stats model` 또는 429의 `Access resets at` | [Gemini CLI Quotas](https://google-gemini.github.io/gemini-cli/docs/quota-and-pricing.html) |
| **Devin (Desktop / CLI)** | 일일 + 주간 소량 쿼터 (수치 비공개) | 캘린더 날짜 기준 **일일 + 주간** (정확한 KST 시각 미공개) | 계정 | Devin Desktop 사용량 미터 / `Settings > Plans` | [Devin Desktop Quotas](https://docs.devin.ai/desktop/accounts/quota), [Self-Serve Plans](https://docs.devin.ai/admin/billing/self-serve) |
| **Junie Lite** | "실질적 무제한" (수치 비공개, 모델 자체 용량 한도, 현재 `OpenAI GPT-6 Luna`) | **정기 카운트다운/리셋 없음** (단, 메인/블로그 `2026-12-31` 문구와 공식 문서 `2026-12-21` 상시 무료 문구 충돌 — 연말 이후 변동 확인 필요) | JetBrains 계정 (API 키 로그인 제외) | `/model` 확인 — 오류 발생 시 일시 대기 | [Junie Lite Docs](https://junie.jetbrains.com/docs/junie-lite.html) |
| **Vaaya** (`vaaya/free`) | 일 **200,000 토큰** / 분당 30요청 (초대당 +10만, 최대 100만) + TTS 5,000자·STT 30분·임베딩 100만 | **매일 03:30 KST** (`00:00 IST` 자정 리셋) | GitHub 계정 (**가입 90일 이상**) | `vaaya.ai/free-llm-api` 대시보드 / `vaaya status` | [Vaaya Free LLM](https://vaaya.ai/free-llm-api) |
| **Freebuff** | 광고 기반 **무료 무제한** (세션당 무제한, 모델 속도·접근은 일일 시간 변동) | **매일 로컬 자정** (daily hours 리셋, `00:00 KST`) | Freebuff 계정 | `Freebuff-OWUI` 브리지 / `/usage` | [Freebuff Privacy](https://freebuff.com/privacy-policy) |
| **Grok Build** | **미확인** (별도 확인 필요) | **미확인** | 계정 / API 키 | 미확인 | `tools/silent-tray/agent-bridge/README.md` |
| **Claude Code** | 자체 무료 한도 없음 (업스트림 종속) | 업스트림 기준 (`FreeLLMAPI` / `Codyssey` 등) | 계정 / API 키 | 연결된 프로바이더 대시보드·응답 | `tools/claude-switch/` |
| **FreeLLMAPI** | 자체 무료 한도 없음 (업스트림 종속) | 물려 있는 무료 제공사별 리셋 시각(Gemini·Groq·OpenRouter 등) | 프로바이더·키별 | FreeLLMAPI / 각 제공사 대시보드 | 업스트림 종속 |
| **OpenClaw** | 자체 무료 한도 없음 (업스트림 종속) | 설정된 프로바이더(BYOK·구독) 한도 기준 | 프로바이더·키별 | 연결된 프로바이더 대시보드·응답 | 업스트림 종속 |
| **Hermes Agent** | 자체 무료 한도 없음 (업스트림 종속) | 설정된 프로바이더(BYOK·구독) 한도 기준 | 프로바이더·키별 | 연결된 프로바이더 대시보드·응답 | 업스트림 종속 |
| **Codex** | 자체 무료 한도 없음 (업스트림 종속) | 설정된 ChatGPT 구독 / OpenAI API 한도 기준 | 계정 / API 키 | ChatGPT / OpenAI 대시보드 | 업스트림 종속 |
| **Meta `Muse_Bot`** | **미확인** | **미확인** (봇 플랫폼 자체 정책) | 계정 | 플랫폼 안내·응답 확인 | 미확인 |
| **Plug and AI** | **미확인** | **미확인** (봇 플랫폼 자체 정책) | 계정 | 플랫폼 안내·응답 확인 | 미확인 |

\* **Duck.ai 비고**: 공식 문서에 `00:00 UTC`(주간은 일요일 `00:00 UTC`)가 명시된 것은 구독자(Plus/Pro) 기준이며, 무료 플랜은 정확한 리셋 시각을 별도로 보장하지 않는다.  
† **Gemini CLI 비고**: 2026-06-18부로 개인 Google 계정 무료 티어(일 1,000요청)와 AI Pro/Ultra 지원이 **Antigravity CLI**로 이관됐다. 무료 API 키 경로(일 250요청, Flash 전용)만 문서표에 남아 있으며, 공식 공지는 유료 키만 보장한다.

---

## 2. 자체 무료 한도 없음 / 업스트림 종속 에이전트

아래 에이전트는 CLI/봇 자체에 독립된 일일 무료 리셋 시각이 없고, **연결된 API 키·업스트림 제공사** 한도를 그대로 따른다.

- **Claude Code**: 순정 구독(Anthropic OAuth) 미사용 시 `FreeLLMAPI` / `Codyssey` 등 업스트림 한도를 따름 (`tools/claude-switch/`).
- **FreeLLMAPI**: 자체 한도가 아니라 뒤에 물린 무료 제공사(Gemini, Groq, OpenRouter 등)별 리셋 시각을 각각 따름.
- **OpenClaw / Hermes Agent / Codex**: 설정된 프로바이더(BYOK / 구독) 한도를 따름.
- **Meta `Muse_Bot` / `Plug and AI`**: 공식 무료 리셋 시각 **미확인** (봇 환경·플랫폼 자체 정책).

---

## 3. 리셋 유형별 자동화·폴백 메모

1. **고정 시각형** (`Pickle` 04:00 KST, `Duck.ai` 09:00 KST, `Gemini API` 17:00/16:00 KST, `Kilo` 매시 정각)
   - 소진 시 **다음 리셋 직후(예: +5분)** 예약 실행이나 폴링으로 작업을 자동 재개하기 좋다.
2. **계정별 시계/카운트다운형** (`Cline`, `Antigravity`, `OpenCode`)
   - 고정 시각을 하드코딩하면 오차가 크다.
   - `Cline`: 에러 본문의 `Try again in Xh Ym` 파싱
   - `Antigravity`: `agy -p "/usage" --output-format json`의 `reset_time` 읽기
   - `OpenCode`: v2.6.3+ 에러 메시지 `Resets at ...` 읽기
3. **장기/용량형** (`Kiro` 월간, `Junie Lite` 용량형)
   - `Kiro` 무료 50크레딧은 월초까지 못 기다리므로 일반 작업용보다는 필요할 때만 아껴 쓴다.
   - `Junie Lite`는 평시 기본 일꾼으로 적합하나, 모델 용량 포화 시 폴백 없이 멈추므로 `OpenAgentRelay`의 `fallback_models` 체인과 묶어 두는 것이 안전하다.
4. **핵심 주의 (`Pickle` 등 자체 자동 재개 미지원 에이전트)**
   - 리셋 시각이 됐다고 스스로 깨어나지 않는 에이전트는 **내장 스케줄러·외부 폴링**이 리셋 이후에 한 번 더 깨워 줘야 한다. (자체 자동 재개를 지원하는 에이전트가 추가되면 그 기능을 우선 활용한다.)

---

## 4. 미확인 / 추가 확인 필요 항목

- **Cline**: Cline의 Replit 합류 공지에 따라 신규 가입 마감 및 크레딧/`ClinePass`는 **2027-01-15까지** 동작 예정(무료 모델 정책 변동 가능).
- **Junie Lite**: 2026-10-02 블로그 각주에는 `2026-12-31` 종료 문구가 있었으나, 2026-12-21 공식 문서에는 만료 없는 상시 무료 티어로 표기되어 있어 연말 이후 재확인 필요.
- **Devin Free / OpenCode Zen**: 정확한 KST 리셋 시각·수치는 공식 문서에 비공개이므로 실제 소진 시 에러 본문을 `docs/architecture/`에 추후 기록 권장.

---

## 5. 에이전트별 예약작업(스케줄·크론) 지원 여부

무료 사용량 리셋 이후 작업을 **자동으로 다시 깨워 실행**하려면 에이전트 자체 스케줄러나 외부 스케줄러가 필요하다. (확인 기준: 2026-12-23)

| 에이전트 | 자체 예약작업 지원 | 방식·특징 | 조건/한계 | 출처 |
| --- | --- | --- | --- | --- |
| **Pickle** | **지원 (내장)** | `scheduled-actions/` (일회성·반복·`check.sh` 조건 실행) | 일일 사용량 소진 중엔 건너뛰고, 04:00 KST 리셋 뒤 다음 실행부터 재개 | 앱 매뉴얼 / `docs/architecture/pickle.md` |
| **Meta `Muse_Bot`** | **지원 (내장)** | 플랫폼 내장 인터벌/크론 스케줄러 (예: `slack-agent-channel-watch` 5분 간격) | 현재 `muse/current-scheduler.md` 기준 운영 중 | [muse-current-scheduler.md](muse/current-scheduler.md) |
| **Hermes Agent** | **지원 (내장)** | `/cron` · `hermes cron` · `cronjob_manage` (일회성·반복·외부 웹훅·**no-agent 스크립트 모드**) | 상주 실행 필요, 결과를 채팅/로컬 파일로 전달 가능 | [Hermes cron.md](https://github.com/NousResearch/hermes-agent/blob/main/apps/docs/content/en/user-guide/features/cron.md) |
| **OpenClaw** | **지원 (내장)** | `openclaw automations` (`openclaw cron` 별칭), 일회성·반복·`--delete-after-run` | 상주 실행 필요, 채팅/웹훅으로 결과 전달 | [OpenClaw Automations](https://docs.openclaw.ai/automation/cron-jobs) |
| **Claude Code** | **지원 (3종)** | ① 세션 내 `/loop`·`CronCreate` (최소 1분, 30일 만료) ② Desktop 태스크 ③ Cloud 태스크 (최소 1시간) | `/loop`는 세션 열려 있어야 함, Cloud는 PC 꺼져도 동작 | [Claude Code Scheduled Tasks](https://code.claude.com/docs/en/scheduled-tasks) |
| **Codex** | **부분 지원** | ChatGPT 데스크톱 앱에서 예약 작업 관리 (CLI 자체 스케줄러 없음) | 로컬 작업은 PC 켜짐 + ChatGPT 데스크톱 앱 실행 유지 필요 | [Everpod 비교(2026-11)](https://everpod.ai/guides/hermes-agent-alternatives) |
| **Antigravity (`agy`)** | **지원 (앱/플랫폼)** | 공식 요금표에 `scheduled tasks` 포함 | CLI 단독 크론 여부·무료 플랜 제한은 미확인 | [Antigravity Pricing](https://antigravity.google/pricing/) |
| **Cline CLI** | **미지원 (외부 필요)** | 헤드리스 CLI 호출만 가능 — Windows 작업 스케줄러·크론 등 외부 래퍼로 주기 실행 | 무료 모델 429 시 `Try again in ...` 확인 후 재시도 필요 | `tools/silent-tray/agent-bridge/slack/` |
| **Kilo / OpenCode / Kiro / Gemini CLI / Junie Lite / Devin CLI** | **미지원 (외부 필요)** | 자체 상주 스케줄러 미확인/없음 — `OpenAgentRelay` + Windows 작업 스케줄러·GitHub Actions 등으로 호출 | 외부 스케줄러에서 실행 시 각 에이전트 한도·리셋 시각을 함께 고려해야 함 | - |
| **DuckChat (`duck.ai`)** | **미지원 (외부 필요)** | 단발 질의/브리지 호출 전용 | 외부 폴링·스케줄러에서 호출 | `OpenAgentRelay` (`cli` 어댑터) |

> **정리**: 리셋 후 자동 재개를 맡길 수 있는 축은 **내장 스케줄러가 있는 `Pickle` · `Muse_Bot` · `Hermes` · `OpenClaw`**(또는 Windows 작업 스케줄러)이고, 나머지 CLI 에이전트들은 이들 스케줄러나 `OpenAgentRelay`를 통해 깨우는 구조가 맞다.

---

## 6. 사용 우선순위 및 데이터 학습·보관 정책 (`as-is` 기준)

> **주의**: 아래 우선순위는 이상적인(to-be) 장기 구조가 아니라, **2026-12-23 현재의 무료 티어·시한부 종료 일정·각사 학습 약관을 기준으로 한 `as-is` 임시 운영안**이다. 약관·무료 정책 변동(`Junie Lite` 2026-12-31 문구 충돌, `Cline` 2027-01-15 종료 등) 시 반드시 갱신한다.

### 6-1. 데이터 학습·민감도 기준 (`2026-12-23` 약관 확인)

| 등급 | 에이전트 / 모델 | 학습·보관 정책 요약 | 출처 |
| --- | --- | --- | --- |
| 🟢 **안전 (학습 미사용)** | **`Junie Lite`** | JetBrains 인프라에서만 추론, **모델 학습 미사용**, 제3자 미공유 | [Junie Lite 블로그](https://junie.jetbrains.com/blog/junie-lite/) |
| 🟢 **안전 (학습 미사용)** | **`Vaaya`** (`vaaya/free`) | 프롬프트 **학습 미사용 + 무보관** (카드 불필요, OpenAI 호환) | [Vaaya Free LLM](https://vaaya.ai/free-llm-api) |
| 🟢 **비교적 안전** | **`DuckChat` (`duck.ai`)** | 프라이빗 프록시 기반 (비공개·학습 제외 목적) | [Duck.ai](https://duckduckgo.com/duckduckgo-help-pages/duckai/usage-limits) |
| 🟢 **안전 (모델 한정)** | **`OpenCode`** 중 `DeepSeek V4.1 Flash Free`, `Hy4 flash Free` | 공식 문서상 Zero-Retention / 학습 미사용 | [opencode#68018](https://github.com/anomalyco/opencode/issues/68018) |
| 🟡 **주의 (조건부)** | **`Cline` 무료 모델** (`2027-01-15` 종료) | 자기 API 키(BYOK)는 미수신. 단, **Cline 계정 제공 무료 모델**은 프롬프트가 텔레메트리·제공사에 전달돼 학습될 수 있다고 명시 | [Cline 약관 분석](https://www.pryv.ai/ai-tools/cline) |
| 🔴 **위험 (학습·개선 O)** | **`Kilo` (`:free` / `kilo-auto/free`)** | 카탈로그 무료 모델 `mayTrainOnYourPrompts: true`, 문서에 *"개인·기밀 데이터 제출 금지"* 명시 | [Using Kilo for Free](https://kilo.ai/docs/getting-started/using-kilo-for-free) |
| 🔴 **위험 (학습·개선 O)** | **`OpenCode`** 대부분 (`Big Pickle`, `Flint 1.1`, `Iceman`, `Nemotron` 등) | 보관·학습·제품 개선에 사용 가능 | [OpenCode Free Models](https://www.betterclaw.io/blog/opencode-free-models) |
| 🔴 **위험 (학습 + 사람 검토)** | **`Gemini API` 무료 키** (Unpaid) | 프롬프트·응답 학습/제품 개선 사용 + **인간 검토자 열람 가능** (*"민감·기밀·개인정보 제출 금지"*) | [Gemini API Terms](https://aistudio.google.com/docs/terms) |
| 🔴 **매우 위험 (광고 + 학습·제3자 판매)** | **`Freebuff`** | 광고 기반 무료. 일부 모델/기능에서 **프롬프트·트레이스 학습 + 제3자 판매/라이선스**, **광고 프로파일링** 가능 (2026-12-26 발효 약관) | [Freebuff Privacy](https://freebuff.com/privacy-policy) |

### 6-2. 우선순위 티어 (`as-is`)

- **민감 데이터·개인정보 포함 작업**: **`Junie Lite` → `DuckChat` → (비상 시) `OpenCode` `DeepSeek`/`Hy4` 2종**만 허용 (`Freebuff`·`Kilo`·`Gemini 무료`·`OpenCode` 스텔스·`Cline` 계정 무료 모델 금지).
- **공개 코드·일반 작업 (시한부·빠른 리셋 선소모)**:
  1. **1티어 (먼저·많이)**: **`Junie Lite`**(실질 무제한, 학습 ❌) → **`Cline` 무료 모델**(`2027-01-15` 종료 시한부)
  2. **2티어 (빠른 리셋 폴백)**: **`Kilo` (`:free`)**(매시 정각 200요청) → **`DuckChat`**(매일 `09:00`) → **`OpenCode`** → **`Gemini API` 무료**(매일 `17:00`) → **`Freebuff`**(공개·일회성 전용, 광고/학습·제3자 판매 약관 주의)
  3. **3티어 (장기·귀한 풀)**: **`Antigravity` (`agy`)**(주간) · **`Devin Free`**(일+주간 소량) · **`Kiro`**(매월 1일 50크레딧, 비상 예비탄)
  4. **전용 티어 (단순 작업 금지)**: **`Pickle`**(외부 웹·전화·예약·검수) · **`Muse_Bot`**(`desktop` 제어·로컬 스케줄러·총괄 보고)
