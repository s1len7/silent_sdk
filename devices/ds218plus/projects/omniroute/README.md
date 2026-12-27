# OmniRoute (ds218plus)

OpenAI 호환 LLM 라우터입니다. OpenUltron 두뇌가 이 서비스를 씁니다 (Vaaya 주력, NAS FreeLLMAPI 예비).

- 포트: 20128
- 구성: `compose.yaml`, 비밀값은 NAS 프로젝트 폴더의 `.env`에만 두고 git에 올리지 않습니다 (`.env.example` 참고).
- 데이터: `data/` 바인드 마운트. `STORAGE_ENCRYPTION_KEY`가 데이터와 묶여 있어 `.env`와 데이터를 쌍으로 백업합니다.
- 배포: DSM Container Manager 프로젝트 `omniroute` (`devices/ds218plus/scripts/synoproj.py`).