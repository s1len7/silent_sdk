---
name: home-assistant
description: NAS(ds218plus)의 Home Assistant를 점검·수정할 때 사용. 자동화·헬퍼·엔티티를 만들거나 고칠 때, .storage 파일을 편집할 때, Assist 파이프라인과 검색 도구를 다룰 때, HA 업데이트와 재시작을 할 때.
metadata:
  author: silent
  origin: adapted
  source: https://github.com/homeassistant-ai/skills
---

# Home Assistant (silent 환경)

일반 모범 사례는 서드파티 스킬 `home-assistant-best-practices`(https://github.com/homeassistant-ai/skills)를 먼저 따르고, 이 스킬은 silent 환경 전용 규칙만 쌓는다. 둘이 충돌하면 이 스킬을 따르고 충돌을 보고한다.

## 환경

- HA는 NAS `silent-nas`의 Container Manager `home-assistant` 프로젝트 안에 있다. 설정 폴더는 NAS `/volume1/docker/home-assistant/config`이다.
- 같은 프로젝트에 freellmapi, searxng, whisper, piper, esphome, eclipse-mosquitto, music-assistant-server가 함께 있다.
- 프로젝트 생성·수정·빌드는 `docker compose`가 아니라 DSM API(`SYNO.Docker.Project`, 도우미 `devices/ds218plus/scripts/synoproj.py`)로 한다. 빌드는 반드시 `build_stream`을 쓴다.
- HA 이미지 태그는 `stable`이고 compose에 `pull_policy: always`가 있어 빌드 때 새 이미지를 받는다. DSM 업데이트 감지는 `latest` 태그만 되므로 stable은 감지되지 않는다.
- HA만 자동 업데이트한다. WUD가 새 버전을 감지하면 Node-RED 웹훅이 DSM API로 home-assistant 프로젝트를 빌드한다. 나머지 서비스는 ntfy 알림만 받는다.

## 식별자 (entity_id)

- 한글 이름으로 만들면 HA가 발음대로 로마자 식별자를 만든다(공기압 → gonggiab). 이를 끄는 설정은 없다.
- 이름은 한글로 만들어 표시 이름을 유지하되, 참조하는 자동화·대시보드를 쓰기 전에 식별자를 원하는 영어로 고정한다.
  - 파일로 만들 때는 등록 정보(`.storage/core.entity_registry`)에 영어 식별자를 미리 넣어 HA가 한글 발음 식별자를 만들 기회를 없앤다.
  - 화면으로 만들 때는 만든 직후 엔티티 설정에서 식별자를 영어로 고친다.
- 만든 뒤에는 실제 등록된 식별자를 확인하고, 자동화가 그 식별자를 참조하는지 대조한 뒤 보고한다. 대조를 안 하면 존재하지 않는 식별자를 참조해 조건이 영원히 안 맞는 버그가 된다(2026-12-20 타이어 공기압 자동화 사례).
- 이미 참조가 생긴 식별자를 바꿀 때는 참조하는 자동화·대시보드를 함께 고친다.

## 설정 파일 편집

- `configuration.yaml`·`automations.yaml`은 백업을 남긴 뒤 고치고, `docker exec home-assistant python3 -m homeassistant --script check_config -c /config`로 검사한다. 반영은 HA 재시작이다.
- `.storage/` 파일은 HA가 실행 중이면 덮어쓰므로 HA 컨테이너를 멈춘 상태에서만 고친다. 파일이 root 소유면 디렉터리 쓰기 권한으로 새 파일을 써서 교체(`os.replace`)하는 방식이 된다.
- HA 재시작은 통합이 많아 수 분 걸린다. 응답 200만으로 기동 완료로 보지 말고, 자동화 트리거 초기화 로그까지 확인한다.
- 중단된 프로젝트 빌드는 이름 충돌 컨테이너(`<해시>_<이름>`, Created 상태)를 남겨 다음 빌드를 실패시킨다. 빌드가 오류 2201로 끝나면 남은 컨테이너를 확인해 지우고 다시 빌드한다.

## 자동화 작성

- 상태 트리거는 `unknown`과 `unavailable`을 구분해 예외처리한다. 둘 다 실제로 뜬다. 재시작이나 수집 재개를 새 사건으로 오인하지 않게, 알림은 `off`에서 `on`으로 바뀔 때만 잡는 것을 기본으로 한다.
- 반복 알림이 싫은 경고는 헬퍼(input_boolean)로 한 번만 알리고, 경고가 전부 꺼지면 헬퍼를 풀어 다음 경고 때 다시 알린다.
- 스크립트 응답은 dict 형태여야 한다. 문자열을 돌려주면 오류가 난다.
- 스크립트는 자동으로 Assist에 노출되지 않는다. `script.<이름>`의 `options.conversation.should_expose`를 직접 켜야 한다.

## Assist와 검색

- 기본 파이프라인은 FreeLLMAPI(`conversation.freellmapi`, 모델 `auto`, Device control 켬)이고 STT는 faster-whisper, TTS는 piper다. Gemini, OpenClaw, OpenRouter 파이프라인도 있다.
- 앱 Assist의 파이프라인 선택은 기기에 저장돼 기본값 변경만으로 바뀌지 않는다.
- 웹 검색은 HA 스크립트 `script.web_search`가 SearXNG(localhost 전용 38083)를 호출하는 방식이다. OpenRouter 웹 검색은 유료라 쓰지 않는다.
- 에이전트에 없는 도구 API를 참조하면 Assist 전체가 실패한다. 통합이 안 올라온 상태의 도구 참조를 남기지 않는다.

## 샤오미

- Xiaomi Miio는 지원하는 장비 종류가 정해져 있어 전체 장비가 보이지 않는다. 전체 장비는 Xiaomi Miot(al-one/hass-xiaomi-miot)가 계정 로그인으로 가져온다.
- 한국 계정 장비는 Singapore(sg) 서버에 저장된다. kr 서버는 없고, Miio와 Miot 모두 국가 목록에 한국이 없다.
- 같은 계정이 cn과 sg 항목으로 나라별 등록될 수 있다. 중복이 아니다.
- Miio 장비 구분 기준은 MAC 주소라 IP가 바뀌어도 새 장비로 인식되지 않는다. 다만 설정에 저장된 주소로 묻기 때문에 공유기에서 IP를 고정 예약하는 편이 좋다.
