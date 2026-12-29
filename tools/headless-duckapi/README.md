# headless-duckapi

duck.ai 무료 모델을 OpenAI 호환 API로 여는 로컬 서버입니다. 원본은 [golaso024/headless-duckapi](https://github.com/golaso024/headless-duckapi) (MIT)이며, API 서버에 필요한 `core/`와 `server/api.js`만 가져왔습니다.

- 주소: `http://127.0.0.1:14675/v1`
- 실행: `run.ps1` 또는 예약 작업 `headless-duckapi`
- 설치: `devices/desktop/scripts/setup-headless-duckapi.ps1`
- 이미지 입력은 OpenAI `image_url` 파트를 그대로 받습니다.
