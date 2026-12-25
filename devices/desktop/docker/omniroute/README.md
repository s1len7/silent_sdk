# OmniRoute

desktop에서 Docker로 돌리는 OmniRoute 모듈입니다. 여러 무료 provider를 하나의 OpenAI 호환 주소로 묶어 씁니다.

- 주소: `http://127.0.0.1:20128` (desktop 안에서만 열림)
- 구성: `docker-compose.yml`(이미지 digest 고정, 볼륨 `omniroute-data` 재사용), `.env.example`(키 이름과 설명만)
- 실제 비밀값은 같은 폴더 `.env`에 두고 git에서 제외합니다. 값은 저장소와 채팅에 적지 않습니다.
- 설치·기동: `devices/desktop/setup.ps1` 전체 셋업 마지막 단계로 실행됩니다. `devices/desktop/scripts/setup-omniroute.ps1` 단독 실행도 됩니다. `.env`가 없거나 필수값이 비면 건너뜁니다.
- provider 연결은 대시보드나 관리 API로 따로 합니다. 키 원본은 Vaultwarden에서 읽어 등록합니다.
