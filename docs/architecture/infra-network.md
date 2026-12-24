# 인프라 네트워크 구조 (DDNS · 역방향 프록시)

> 기존 `infra-ddns.md`(28줄)와 `infra-subdomain-reverse-proxy.md`(87줄)를 4기준(같은 수명·함께 열람·200줄 이하·40줄 미만 단편 해소)에 따라 하나로 통합한 문서다.

## DDNS 관리 구조 (`silent_sdk`)

### 1. 보안 원칙 (공개 저장소 분리)
- **`config/ddns.json`**: 실제 도메인 목록과 식별자가 들어가므로 `.gitignore`로 제외하고 로컬에만 둡니다. 저장소에는 `config/ddns.example.json` 템플릿만 유지합니다.
- **`.env`**: `DUCKDNS_TOKEN`, `FREEDNS_UPDATE_URL` 등 토큰·업데이트 URL은 `.env`에만 보관하며 절대 Git에 올리지 않습니다.

### 2. 보유 DDNS 역할 분담
| 도메인 | 갱신 주체 (`updater`) | 용도 | 이메일(`MX`) 적합성 |
| --- | --- | --- | --- |
| `[identifier].iptime.org` | `router` (ipTIME 공유기) | 공유기 외부 접속 | 불가 |
| `[identifier].synology.me` | `nas` (Synology DSM) | NAS DSM·HTTPS 접속 | 제한적/비권장 |
| `[identifier].duckdns.org` | `sdk` (`manage-ddns.mjs`) | 스크립트 기반 동적 IP 갱신 | 불가 (`A`/`AAAA`/`TXT` 중심) |

### 3. 사용 방법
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

### 관련 문서

- [setup-log-reporting.md](setup-log-reporting.md)

---

## 서브도메인 역방향 프록시 생성 절차 (Synology DSM)

하나의 외부 `HTTPS 443` 포트를 공유하면서 서브도메인(`<service>.<base-domain>`)별로 내부 서비스를 안전하게 분기하는 표준 절차다.

```mermaid
flowchart LR
    Client["외부 클라이언트<br/>HTTPS :443"] --> Router["공유기 포트포워딩<br/>TCP 443 → &lt;nas-ip&gt;:443"]
    Router --> DSM["Synology DSM 역방향 프록시<br/>(도메인별 분기 + TLS 종료)"]
    DSM --> SvcA["&lt;service-a&gt;.&lt;base-domain&gt;<br/>→ http://&lt;target-a-ip&gt;:&lt;port-a&gt;"]
    DSM --> SvcB["&lt;service-b&gt;.&lt;base-domain&gt;<br/>→ http://&lt;target-b-ip&gt;:&lt;port-b&gt;"]
```

### 0. 사전 준비

- **공유기 포트포워딩**: 외부 `TCP 443` → 내부 `<nas-ip>:443`으로 1회만 연결돼 있어야 한다.
  - Let's Encrypt 신규 인증서 발급 시에는 검증을 위해 외부 `TCP 80` → 내부 `<nas-ip>:80`도 임시로 열려 있어야 한다.
- **내부 방화벽**: 대상 PC/서비스 방화벽에서 `<target-port>` 인바운드를 **NAS(`<nas-ip>`) 출발지에서만** 허용한다.

---

### 1. 역방향 프록시 규칙 생성

**경로**: `Control Panel` → `Login Portal` → `Advanced` → `Reverse Proxy` → `Create`

| 구분 | 항목 | 템플릿 입력값 |
| --- | --- | --- |
| 기본 | **Reverse Proxy Name** | `<service-name>` |
| Source | **Protocol** | `HTTPS` |
| Source | **Hostname** | `<service>.<base-domain>` |
| Source | **Port** | `443` |
| Source | **Enable HSTS** | 필요 시 체크 (기본 미체크) |
| Source | **Access control profile** | 필요 시 지정 (기본 `Not configured`) |
| Destination | **Protocol** | `HTTP` *(또는 대상이 TLS면 `HTTPS`)* |
| Destination | **Hostname** | `<target-ip>` *(NAS 자체 서비스면 `localhost`)* |
| Destination | **Port** | `<target-port>` |

입력 후 **`Save`**를 누른다.

> **주의**: `Source → Protocol`이 `HTTP`인 채로 `443`을 넣으면 `"This port number is used by another application."` 오류가 발생한다. 반드시 **`HTTPS`**로 선택한다.

---

### 2. SSL/TLS 인증서 발급

**경로**: `Control Panel` → `Security` → `Certificate` → `Add`

1. **Add a new certificate** 선택 → `Next`
2. **Get a certificate from Let's Encrypt** 선택 → `Next`
3. 아래 템플릿 값 입력 후 완료:
   - **Domain name**: `<service>.<base-domain>`
   - **Email**: `<admin-email>`
   - **Subject Alternative Name**: *(선택)* 추가 도메인이 있으면 `;`로 구분해 입력

> 기존 인증서를 삭제하거나 수정할 필요 없이, 새 서브도메인용 인증서를 별도로 추가하면 된다.

---

### 3. 인증서와 역방향 프록시 연결

**경로**: `Control Panel` → `Security` → `Certificate` → 상단 **`Settings`**

1. 목록에서 방금 만든 **`<service>.<base-domain>`** 행을 찾는다.
2. 오른쪽 드롭다운에서 **2단계에서 발급한 인증서**를 선택한다.
3. 다른 서비스 행은 그대로 두고 **`OK`**를 눌러 저장한다.

---

### 4. 동작 확인

외부 네트워크(또는 셀룰러 LTE/5G)에서 아래 명령으로 확인한다.

```bash
curl -sS -i https://<service>.<base-domain>/<health-path>
```

- `HTTP/2 200` (또는 서비스 기대 상태 코드)과 유효한 TLS 응답이 돌아오면 완료다.

---

### 5. 자주 겪는 증상 빠른 진단

| 증상 | 주요 원인 | 조치 |
| --- | --- | --- |
| `This port number is used by another application.` | `Source → Protocol`이 `HTTP`로 선택됨 | `HTTPS`로 변경 후 `443` 입력 |
| `TLS unrecognized name` | `443` 규칙 미저장 또는 인증서 매핑 누락 | 1단계 `Save` 및 3단계 `Settings` 매핑 확인 |
| `SSL: no alternative certificate subject name matches` | 서브도메인에 기존 다른 도메인 인증서가 물려 있음 | 2~3단계에서 전용 인증서 발급·지정 |
| `Connection timed out` | 공유기 `443` 대상 IP 오설정 또는 방화벽 차단 | 공유기 `443 → <nas-ip>:443` 및 DSM 방화벽/해외 IP 규칙 확인 |
