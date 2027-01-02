# OmniRoute (ds218plus)

OpenAI 호환 LLM 라우터입니다. OpenUltron 두뇌가 이 서비스를 씁니다 (Vaaya 주력, NAS FreeLLMAPI 예비).

- 포트: 20128
- 구성: `compose.yaml`, 비밀값은 NAS 프로젝트 폴더의 `.env`에만 두고 git에 올리지 않습니다 (`.env.example` 참고).
- 데이터: `data/` 바인드 마운트. `STORAGE_ENCRYPTION_KEY`가 데이터와 묶여 있어 `.env`와 데이터를 쌍으로 백업합니다.
- 배포: DSM Container Manager 프로젝트 `omniroute` (`devices/ds218plus/scripts/synoproj.py`).
- 이미지 버전: `cheaperinference/omniroute` **v3.8.57** digest 고정 (`compose.yaml`). v3.8.56 이하는 심각한 보안 취약점이 있어 v3.8.57 이상이 필요하다 ([v3.8.57 릴리스](https://github.com/cheaper-inference/OmniRoute/releases/tag/v3.8.57)).
  - 컨테이너 갱신: NAS에서 `compose.yaml`을 최신으로 받은 뒤 프로젝트를 다시 만든다. 데이터(`data/`)와 `.env`는 그대로 둔다.
  - v3.8.56 이하가 인터넷·터널·리버스 프록시로 접근 가능했거나 그랬을 수 있으면 업데이트만으로 부족하다: 제공자 API 키 교체(로그인 계정은 제공자 사이트에서 세션 종료 후 재연결), OmniRoute의 API 키·동기화 토큰·원격 접근 토큰 삭제 후 재발급, 대시보드 비밀번호 변경.
  - 올리기 전에 릴리스 노트의 "Before you upgrade"를 확인한다(API 키 엔드포인트 제한·RPD·예산 강제 등 동작 변경 있음).