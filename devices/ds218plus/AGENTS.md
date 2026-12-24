> 이 파일의 규칙은 [공통 규칙](../../AGENTS.md)에 더해 적용됨 (공통 규칙도 함께 읽고 따를 것)

## ds218plus 전용

- 대상: Synology DS218+ (DSM 7.4, Celeron J3355, RAM 12GB, 2베이). 프로젝트는 `/volume1/docker/<프로젝트>`로 통일하며, 재설치 자동화가 목적이 아니므로 전체 설치 진입점(`setup`)을 두지 않는다.
- **CLI 작업은 DSM GUI와 상태가 어긋나지 않게 한다.** DSM이 관리하는 파일·설정을 CLI로 직접 고치지 않으며, DSM 설정(공유 폴더, 사용자, 권한 등)은 스크립트로 바꾸지 않는다.
- 제어는 ssh 키 인증(`BatchMode=yes`, 비대화형)으로 실행한다.
- 프로젝트 생성·수정·빌드·시작·중지·삭제는 `docker compose`가 아니라 **DSM API(`SYNO.Docker.Project`)** 및 [scripts/synoproj.py](scripts/synoproj.py)로 한다.
  - 빌드 시 `build` 대신 **반드시 `build_stream`(`id`)**을 사용한다 (`build`는 프로필을 만들지 않아 이후 제어 실패).
  - **실행 중인 프로젝트에는 시험 삼아 `stop`·`restart`를 하지 않는다.**
  - `delete`는 이미지까지 삭제한다. 폴더 이동·이름 변경은 `delete` → 이동 → `create` → `build_stream` 순서로 한다.
- Home Assistant와 함께 쓰는 서비스(음성, MQTT, Music Assistant, ESPHome 등)는 별도 프로젝트 대신 `home-assistant` 프로젝트에 넣는다.
  - HA 설정 수정 전 `.agents/skills/home-assistant/SKILL.md`와 `home-assistant-best-practices`를 읽고, 백업 후 `check_config` 검사 → HA 재시작 → 외부 접속을 확인한다.
  - **`.storage/` 파일은 반드시 HA 컨테이너를 멈춘 상태에서만 수정한다.**
- 프로젝트를 추가·삭제하거나 포트를 바꾸면 [Homepage 상태판](projects/homepage/app/config/services.yaml)과 `README.md` 프로젝트 표도 함께 고친다.
- 비밀번호·토큰은 compose에 직접 쓰지 말고 `.env`에서 `${변수}`로 읽는다 (저장소에는 빈 `.env.example`만).
- 자동 업데이트는 허용 목록 프로젝트만 수행하며, 메이저 버전 업그레이드와 버전 고정 태그는 그대로 올리지 않는다.
- 상세 API 호출법·볼륨/포트 번호 규칙·WUD 스케줄은 [README.md § Container Manager 운영 규칙·API 매뉴얼](README.md#container-manager-운영-규칙api-매뉴얼)을 따른다.
