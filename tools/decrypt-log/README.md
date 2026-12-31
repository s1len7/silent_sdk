# decrypt-log

셋업 실패 로그 묶음(`.enc`)을 복호화하는 도구입니다. 개인키가 있는 NAS에서만 실행합니다.

- 사용법: `decrypt-log.py <파일.enc> <출력 폴더> [개인키 경로]`
- NAS 배포본: `/volume1/homes/silent/silent-inbox/decrypt-log.py` (개인키 `log-private.pem`도 같은 폴더)
- 형식: `silent-log-v3` (머리글, RSA-OAEP로 감싼 AES 키, IV, AES-256-CBC 암호문, HMAC-SHA256 태그). 태그가 맞지 않으면 복호화하지 않습니다. 옛 이름 `SILENTSDK-LOG-3`도 읽습니다. 구형 1/2 형식은 태그가 없어 경고 후 해제합니다.
- 압축 해제 방어: 파일 개수 상한 100개, 해제 총량 상한 25MB, 절대경로와 `..` 경로 차단. 검사를 통과한 파일만 씁니다.
- 로그 수신 서버와 보관 정책은 [devices/ds218plus/projects/silent-inbox](../../devices/ds218plus/projects/silent-inbox/README.md), 설계는 [.agents/architecture/setup-log-reporting.md](../../.agents/architecture/setup-log-reporting.md)를 보십시오.
