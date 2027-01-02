# Project Todos

silent_sdk 개선 작업 목록입니다. 
<!-- Active 항목이 끝나면 [x]로 바꿔 TODO-archive.md의 Completed 맨 밑으로 옮깁니다. -->

## Ongoing(상시)
<!-- 상시 항목은 완료체크하지 않는다. 상시이기때문 -->
- [ ] `AGENTS.md` refactoring
- [ ] `.silent/rules/` refactoring
- [ ] `.agents/skills/` refactoring

## Active

- [ ] GitHub Pages(`docs/index.html`)에 `StatiCrypt` AES-256 암호화 적용 (`PAGES_ENCRYPT` true/false 원복 스위치 + `PAGES_PASSWORD` Secret + `.github/workflows/pages.yml` + `Settings → Pages → GitHub Actions`) (2026-12-28)
- [ ] GLaDOS 컨셉 적용 (2026-12-28 계획)
  - ① 무료 성능 확보: Piper 시험 파이프라인으로 페르소나 말투·길이 검증, 테마 `eye`
  - ② 유료 연동 테스트 최소: ElevenLabs 라이브러리 무료 미리듣기, 한국어 짧은 문장 1회(약 25크레딧)
  - ③ 둘 다 성공 시 실사용 적용: ElevenLabs 파이프라인을 위성에 지정, 기본 파이프라인은 무료 유지, 월 예산 8,000크레딧, 잔량 2,000 이하 무료 폴백 자동화
  - 단계: 0 오버레이 확인(낮) → 1 테마 eye+모듈 보장 키 → 2 페르소나 에이전트(도구 assist+assist_alarms, 텍스트 10건 검증) → 3 무료 시험 파이프라인 → 4 목소리 선정 → 5 실사용 파이프라인 → 6 예산·폴백 → 7 효과음·장치 이름(엔티티 영향 확인 후) → 8 호출어 glados 전환(12-31 측정 분석 후)
  - 페르소나: 한국어 존댓말, 정중하지만 은근히 비꼬는 투, 최대 두 문장 60자, 실용 명령 실행 우선
  - 결정 항목: 테마 eye 추천, 말투 초안 수준, 목소리 라이브러리 우선, 예산 8,000/폴백 2,000
- [ ] 음성 채팅 허브 오픈소스 프로젝트 구상 (2026-12-28)
  - 브라우저에서 접근 가능하고, Home Assistant·OpenUltron 등과 서로 소통 가능해야 한다
    - 단, 아예 새로만들어서 OpenUltron을 대체하는것도 가능함(작업양과 시간에 따라 판단해야함)
      - 생각해본 이름은 open-agent-smith
        Open-source Personal Electronic Network 
        Artificial General Electronic Nexus Terminal 
        Smart Management Intelligence Throughout Hardware
  - HA Assist 채팅처럼 세션이 끝나면 사라지지 않고 대화 기록이 누적 관리돼야 한다
  - 한 페이지에서 제어 가능한 서비스들의 채팅 기록이 누적돼 보여야 한다
  - OpenUltron HUD·GLaSSIST처럼 음성 UI(듣는 중·생각 중·말하는 중)가 표현돼야 한다
  - 음성 입력이 기본이고, 텍스트 입력은 플랜 B로 지원한다
  - 페이지 UI는 폰, 태블릿, TV, PC를 지원해야한다
- [ ] desktop vercel 테스트
- [ ] desktop figma 테스트
- [ ] desktop lovable 테스트
- [ ] GLaSSIST·HA 음성 설정 백업: setup-glassist 보장값을 실제 값(임계값 0.75/0.75, 대화 타임아웃 30초, 침묵 종료 1.5초, 노이즈 게이트 10dB)으로 맞추고, sherpa-test 파이프라인·에이전트 프롬프트 구성을 저장소 문서에 기록
- [ ] `tools/silent-hub/control-chat-ui/stt.py`에 [voxtype](https://github.com/peteonrails/voxtype) `--oneshot` 방식 검토: 유휴 RAM 0MB 절약 vs 호출 시 모델 재로딩 지연 실측·비교 (도입 전 라이선스 확인) (2026-12-31)

- [ ] TODO: 워크스페이스 리브랜딩 - silent_sdk > silent-adk

- [ ] tools/* 각각 디렉토리 구조 리팩토링 하기(현재는 *.log, *.json, *.py, *.txt등 너무 여러 성격의 파일들이 섞여있음)
- 예: tools/*/test   # test 관련파일
- 예: tools/*/config # 설정파일
  ...
- devices/desktop/scripts/setup-powertoys.ps1 기능추가: 순정 zoomit 삭제후 powertoy내의 zoomit 기능 활성화하기
- TODO: 기능추가 - silent-hub 탭에 있는 버전정보 제거하고, 대신 더 상위에있는 메뉴바에 버전정보, 현재일시 표시하기
- TODO: 기능추가 - silent-hub 안드로이드 폰연결 - 페어링 기능 추가
- TODO: 기능추가 - silent-hub 안드로이드 폰연결 - tailscale 주소도 표시
- TODO: 디버깅 - silent-hub > Services > Windows Sandbox OFF 상태일때 [Enter]로 실행 안됨

---

완료된 항목(`- [x]`)은 [TODO-archive.md](TODO-archive.md)에 모아 둡니다.
