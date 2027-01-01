# reverse-api-engineer

API 없는 웹사이트를 브라우저로 탐색하며 뒤의 요청을 기록하고, 타입 있는 API 클라이언트 코드를 만들어 동작까지 확인하는 도구([kalil0321/reverse-api-engineer](https://github.com/kalil0321/reverse-api-engineer), MIT)다. Claude Code·Codex·Cursor·OpenCode 등 기존 에이전트를 두뇌로 쓴다.

## 1. 설치

desktop 셋업 모듈이 설치와 설정을 보장한다.

```powershell
& "$HOME\silent_sdk\devices\desktop\scripts\setup-reverse-api-engineer.ps1"
```

- PyPI `reverse-api-engineer==0.20.0`을 uv tool로 설치한다(uv가 없으면 공식 standalone installer로 `~/.local/bin`에 함께 설치).
- 다시 실행 시: 명령이 있고 버전이 0.20.0이며 아래 보장값이 설정에 있으면 건너뛴다. 빠진 부분만 복구한다.
- 실제 탐색에는 Node.js/npx와 Chrome이 필요하다(전체 셋업의 nodejs·chrome 단계가 설치).

## 2. 설정과 데이터 위치

| 구분 | 위치 | 내용 |
| --- | --- | --- |
| 설정 템플릿 | `tools/reverse-api-engineer/config.example.json` (이 폴더) | 보장값 원본. 비밀값 없음 |
| 실행 래퍼 | `tools/reverse-api-engineer/rae.ps1` (이 폴더) | 데이터 위치를 고정해 실행 |
| 실제 데이터 | `~/.reverse-api/` (저장소 밖) | 설정·기록(HAR)·생성 클라이언트·브라우저 프로필 |
| 오프라인 분석기 | `tools/reverse-api-engineer/analyze_har.py` (이 폴더) | HAR 요약·악성 요청 탐지·민감값 마스킹(표준 라이브러리만 사용) |
| 분석기 룰셋 | `tools/reverse-api-engineer/upstream/` (이 폴더) | OWASP CRS·gitleaks 원본 스냅샷과 라이선스 |

보장값은 템플릿이 정본이고, 모듈이 실제 데이터 폴더의 `config.json`에 반영한다. 템플릿에 없는 키는 사용자가 바꾼 값을 그대로 둔다.

- `sdk: opencode`, `opencode_model: big-pickle` — 무료 OpenCode 경로가 설정 기본값이다(도구 기본값인 Claude 로그인·유료 경로 대신; 모델 선택 기준은 [device-and-setup.md §2](../../.silent/rules/device-and-setup.md#2-ai-모델-선택)).
- `hide_credentials: true` — 쿠키·토큰·키·비밀번호를 모델에게 가려서 보여준다.
- `agent_provider: chrome-mcp`, `output_language: python`

데이터를 저장소 안에 두지 않는 이유: 기록 파일(HAR)과 생성된 클라이언트의 `.env`에는 실제 쿠키·토큰이 평문으로 남는다. silent_sdk는 공개 저장소라, 데이터 폴더가 저장소 안에 있으면 실수 커밋 한 번으로 유출된다. 생성된 클라이언트 코드는 검토한 뒤 필요한 것만 저장소로 복사해 온다.

## 3. 사용법

```powershell
# 데이터 위치를 고정한 래퍼로 실행 (권장)
& "$HOME\silent_sdk\tools\reverse-api-engineer\rae.ps1" agent --headless -u https://example.com/jobs -p "List open roles"

# 설치된 명령 직접 실행 (RAE_HOME이 저장소 안을 가리키지 않을 때만)
reverse-api-engineer agent --headless -u https://example.com/jobs -p "List open roles"

# 실행 전 점검만 (브라우저·모델 호출 없음)
reverse-api-engineer agent --headless --dry-run -u https://example.com/jobs -p "List open roles"

# 기록 삭제 (미리보기 후 실행)
reverse-api-engineer purge --all --dry-run
reverse-api-engineer purge --all
```

## 4. 주의

- 텔레메트리: 자체 코드에 텔레메트리·분석 전송이 없음을 2026-12-29 격리 실측으로 확인했다. 모델 호출은 설정한 에이전트 쪽으로 나간다.
- 자격증명 가리기는 완전하지 않다. 스크린샷·페이지 내용·도구 오류로는 비밀값이 모델에 보일 수 있다고 공식 문서가 밝힌다. 비밀값 취급 기준은 [SECURITY.md](../../SECURITY.md)에 있다.
- 로그인한 사이트를 다룬 뒤에는 `purge`로 기록을 지울 수 있다. 생성 클라이언트의 `.env`에는 실제 값이 들어간다.
- 실제 탐색·클라이언트 생성은 아직 미확인이다(2026-12-29 기준 설치·dry-run까지 실측). 무료 OpenCode 경로로 실제 생성이 되는지는 첫 실사용 때 확인한다.
- 업데이트: 버전을 올릴 때는 모듈의 `$raeVersion`을 바꾸고 다시 실행한다.

## 5. 오프라인 HAR 분석 (`analyze_har.py`)

`rae`가 남긴 `.har` 기록을 외부 네트워크 호출 없이 분석한다. 표준 라이브러리만 쓰며, 공격 탐지는 자체 정규식을 만들지 않고 검증된 오픈소스 룰셋에 위임한다.

```powershell
# 사람이 읽는 요약
py -3 tools\reverse-api-engineer\analyze_har.py capture.har

# JSON 출력(CI·자동화용)
py -3 tools\reverse-api-engineer\analyze_har.py capture.har --json

# 탐지 시 종료 코드 1을 원할 때(기본은 탐지가 있어도 0)
py -3 tools\reverse-api-engineer\analyze_har.py capture.har --strict
```

- **기본 요약**: 엔드포인트(메서드+경로)별 요청 수, HTTP 메서드·상태코드 분포, 평균·최대 응답시간(ms), 민감 헤더(`Authorization`·`Cookie`·`Set-Cookie` 등)와 쿠키 이름·존재 여부. 값은 항상 `<redacted>`로만 출력한다.
- **탐지 결과**: 규칙 ID(`rule_id`) + 원본 룰 ID(`source_rule_id`) + 심각도 + 위치·패턴·URL. URL 쿼리도 민감 이름·민감값·gitleaks 일치값을 `<redacted>`로 바꿔 출력한다.
- **종료 코드**: `0`=정상 리포트(탐지 포함, `--strict`가 아니면 항상 0), `1`=`--strict`에서 탐지 있음, `2`=입력/파싱 오류 또는 룰셋 누락. 룰셋이 없으면 `--crs-dir`·`--gitleaks-config` 안내와 함께 `2`로 끝난다.

### 탐지 규칙 ID와 오픈소스 출처

| `rule_id` | 위임하는 오픈소스 룰셋 | 비고 |
| --- | --- | --- |
| `SQLI` | OWASP CRS `attack-sqli` (942xxx) | `UNION SELECT`, `sleep()` 등 CRS `@rx`/`@pmFromFile` 룰 |
| `XSS` | OWASP CRS `attack-xss` (941xxx) | `<script>`, `onerror=` 등 CRS `@rx` 룰 |
| `PATH_TRAVERSAL` | OWASP CRS `attack-lfi` (930xxx 중 제한파일 외) | `../`, `%2e%2e%2f`, `/etc/passwd` 등 |
| `SSRF_OR_CMDI` | OWASP CRS `attack-ssrf`·`attack-rce` (934xxx·932xxx) | `169.254.169.254`, `; cat /etc/passwd`, `\| whoami` 등 |
| `AUTH_BRUTE_OR_PROBE` | OWASP CRS `attack-reputation-scanner`(913xxx)·제한파일 접근(930130/930140) + 동일 경로 401/403 3회 이상 상관 규칙 | `/.env`, `/.git/config` 탐색과 401/403 반복. 반복 횟수 상관은 패턴 규칙이 아니라 로컬 카운터다 |
| `SENSITIVE_EXPOSURE` | gitleaks 기본 설정(`gitleaks.toml`) | 쿼리 스트링·응답 본문·응답 헤더·요청 본문의 평문 키/토큰. 종류(`source_rule_id`)·위치만 보고하고 값은 `<redacted>` |

| 오픈소스 | 공식 사이트 | GitHub 저장소 | 라이선스 | 고정 버전(커밋) | 저장 위치 |
| --- | --- | --- | --- | --- | --- |
| OWASP Core Rule Set (CRS) | <https://coreruleset.org/> | <https://github.com/coreruleset/coreruleset> | Apache-2.0 | v4.32.0 (`8721d76b6a308862871bf9ce7f00f4886a49da10`) | `upstream/coreruleset/` (`LICENSE`, 선택한 `rules/*.conf`·`*.data`) |
| gitleaks | <https://gitleaks.io/> | <https://github.com/gitleaks/gitleaks> | MIT | v8.30.1 (`83d9cd684c87d95d656c1458ef04895a7f1cbd8e`) | `upstream/gitleaks/` (`LICENSE`, `gitleaks.toml`) |

- 원본 파일은 수정하지 않고 바이트 그대로 벤더링했다. 라이선스 전문은 [upstream/coreruleset/LICENSE](upstream/coreruleset/LICENSE), [upstream/gitleaks/LICENSE](upstream/gitleaks/LICENSE)에 있다.
- CRS는 v4.32.0의 `REQUEST-913`·`REQUEST-930`·`REQUEST-932`·`REQUEST-934`·`REQUEST-941`·`REQUEST-942` 파일과 그 데이터 파일만 포함한다. gitleaks는 v8.30.1 기본 설정을 그대로 쓴다.
- 룰셋을 갱신할 때는 `upstream/`의 해당 스냅샷을 교체하고 `analyze_har.py`의 `CRS_VERSION`·`GITLEAKS_VERSION` 주석과 이 표의 버전·커밋을 함께 고친 뒤 아래 테스트를 다시 돌린다.

### 엔진 범위와 한계

- Python 표준 라이브러리로 CRS `SecRule`의 PL1 탐지 규칙 부분집합(`@rx`, `@pmFromFile`, `@pm`, `@contains`, 단순 비교 연산자와 주요 `t:` 변환)을 실행한다. ModSecurity/Coraza 전체 엔진이 아니므로 이상 점수 누적·응답 단계 룰·PL2 이상 룰·`chain`은 평가하지 않는다.
- CRS의 `@detectSQLi`·`@detectXSS`(libinjection C 연산자)는 표준 라이브러리만으로 실행할 수 없어 건너뛰며, 그 수와 사유를 JSON `engine.crs.skipped`에 남긴다. 따라서 libinjection에만 걸리는 짧은 페이로드(예: 따옴표만 있는 `' OR 1=1`)는 CRS `@rx` 룰이 잡지 못하면 탐지되지 않을 수 있다. 이 경우 외부에 libinjection 연동 엔진을 두거나 별도 검증 도구를 쓰는 것이 다음 단계다.
- gitleaks 설정 중 파일 경로 전용 룰(예: `.tf`, `.yaml` 파일 대상)은 HTTP 콘텐츠에 적용되지 않아 건너뛰고 `engine.gitleaks.skipped`에 남긴다.
- 테스트는 합성 HAR만 쓰며 외부 네트워크·실제 데이터는 0건이다.

```bash
python3 -m unittest discover -s tools/reverse-api-engineer/tests -v
```

상세 테스트 안내는 [tests/README.md](tests/README.md)를 본다.
