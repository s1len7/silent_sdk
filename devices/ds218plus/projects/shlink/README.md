# Shlink

단축 URL 자동 생성 서비스입니다.

- 본체: NAS 포트 38084, DSM 역방향 프록시 443으로 `go.<synology-ddns>.synology.me`에 공개합니다.
- 관리 화면: NAS 포트 38085, 내부망 전용입니다.
- 데이터베이스: PostgreSQL(`shlink-db`), 외부 포트가 없습니다.
- 비밀값은 NAS `/volume1/docker/shlink/.env`에만 둡니다. 예시는 `.env.example`을 참고합니다.
- 데이터 폴더 하위 디렉터리는 컨테이너 사용자(1001)가 쓸 수 있게 권한을 열어야 합니다.
