# tests

[analyze_har.py](../analyze_har.py)의 오프라인 HAR 분석 회귀 테스트다. 실제 개인·외부 데이터는 쓰지 않고 테스트 안에서 합성 HAR를 만들어 메모리/임시 폴더에 저장한다. 외부 네트워크 호출도 없다.

```bash
python3 -m unittest discover -s tools/reverse-api-engineer/tests -v
```

## 덮는 범위

- 정상 트래픽: 엔드포인트별 요청 수·메서드/상태코드 분포·평균/최대 응답시간, 탐지 0건.
- OWASP CRS 룰 위임: `UNION SELECT`(942190), `sleep()`(942160), `<script>`(941110), `onerror=`(941120), `../` 경로 순회(930100/930110/930120), `%2e%2e%2f`(930100), SSRF 메타데이터 주소(934110), `; cat /etc/passwd`(932160), `| whoami`(932235 계열).
- 탐색·인증 실패: `/.env`·`/.git/config`(930130), 같은 경로 401/403 3회 이상 상관 탐지와 2회 이하 미탐지.
- 민감정보: gitleaks `github-pat`/`generic-api-key` 탐지, 쿼리·응답·민감 헤더(`Authorization`·`Cookie`·`Set-Cookie`) 값이 텍스트·JSON 어디에도 원문 노출되지 않고 `<redacted>`로만 나오는지 검증.
- 방어·계약: 깨진 JSON, `log`/`entries` 누락·형식 오류는 종료 코드 2, 빈 `entries`는 정상 0건, `--strict`일 때만 탐지 시 1, JSON 계약과 룰셋 출처·라이선스 메타데이터, CRS 디렉터리 누락 시 설치 안내.
- 출처: [README.md](../README.md)의 공식 사이트·GitHub 저장소·라이선스 3필드와 벤더링한 라이선스 파일 존재, 분석기 소스에 네트워크 클라이언트 import가 없는지 검사.
