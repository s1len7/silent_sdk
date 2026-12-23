# DDNS 관리 구조 (`silent_sdk`)

## 1. 보안 원칙 (공개 저장소 분리)
- **`config/ddns.json`**: 실제 도메인 목록과 식별자가 들어가므로 `.gitignore`로 제외하고 로컬에만 둡니다. 저장소에는 `config/ddns.example.json` 템플릿만 유지합니다.
- **`.env`**: `DUCKDNS_TOKEN`, `FREEDNS_UPDATE_URL` 등 토큰·업데이트 URL은 `.env`에만 보관하며 절대 Git에 올리지 않습니다.

## 2. 보유 DDNS 역할 분담
| 도메인 | 갱신 주체 (`updater`) | 용도 | 이메일(`MX`) 적합성 |
| --- | --- | --- | --- |
| `[identifier].iptime.org` | `router` (ipTIME 공유기) | 공유기 외부 접속 | 불가 |
| `[identifier].synology.me` | `nas` (Synology DSM) | NAS DSM·HTTPS 접속 | 제한적/비권장 |
| `[identifier].duckdns.org` | `sdk` (`manage-ddns.mjs`) | 스크립트 기반 동적 IP 갱신 | 불가 (`A`/`AAAA`/`TXT` 중심) |

## 3. 사용 방법
1. `config/ddns.example.json`을 `config/ddns.json`으로 복사해 실제 도메인을 입력합니다.
2. `.env`에 `DUCKDNS_TOKEN=...`을 채웁니다.
3. 상태 확인:
   ```bash
   node tools/ddns/manage-ddns.mjs status
   ```
4. SDK 담당 도메인(`updater: "sdk"`) 갱신:
   ```bash
   node tools/ddns/manage-ddns.mjs update
   ```

## 관련 문서

- [setup-log-reporting.md](setup-log-reporting.md)
