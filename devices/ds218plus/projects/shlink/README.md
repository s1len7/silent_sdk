# Shlink

단축 URL 자동 생성 서비스입니다.

- 본체: NAS 포트 38084, DSM 역방향 프록시 443으로 `go.<synology-ddns>.synology.me`에 공개합니다.
- 관리 화면: NAS 포트 38085, 내부망 전용입니다.
- 데이터베이스: PostgreSQL(`shlink-db`), 외부 포트가 없습니다.
- 비밀값은 NAS `/volume1/docker/shlink/.env`에만 둡니다. 예시는 `.env.example`을 참고합니다.
- 데이터 폴더 하위 디렉터리는 컨테이너 사용자(1001)가 쓸 수 있게 권한을 열어야 합니다.

## DSM 역방향 프록시 (백업 기록)

DSM 설정은 저장소에 자동 백업되지 않으므로 규칙을 여기에 적어 둡니다. 재설치 때 이 값으로 다시 만듭니다.

- 규칙 이름: `shlink`
- 앞단: `go.<synology-ddns>.synology.me`, 포트 443, HTTPS, HSTS 켬
- 뒷단: NAS 주소, 포트 38084, HTTP
- 인증서: Synology QuickConnect 와일드카드 인증서를 이 서비스에 연결
- 프록시 시간 초과: 60초
