> 이 파일의 규칙은 [공통 규칙](../AGENTS.md)과 [규칙 색인](../.silent/rules/README.md)에 더해 적용됨

# 장비 폴더 공통 로컬 계약

## 경계·구조

- 장비마다 `devices/<장비>/` 폴더 하나. 한 장비 작업에서 다른 장비 폴더는 수정하지 않는다.
- 전체 설치 진입점은 `devices/<장비>/setup.ps1` 또는 `setup.sh`로 통일한다(Proxmox는 `setup_host`·`vm/<VM>/setup_vm`, `ds218plus`는 없음).
- 공용 스크립트를 고치면 영향을 받는 장비를 함께 확인한다: `devices/desktop/scripts/` → `titan-s260`·`thinkpad-s2-2g`, `devices/generic-windows/scripts/` → `desktop`·`titan-s260`·`thinkpad-s2-2g`, `devices/pi4-display/scripts/` 공통 모듈 → `pi5`(사용 중단).
- 새 장비 추가 시 `AGENTS.md`·`CLAUDE.md`·`GEMINI.md`·`README.md`를 만들고 루트 `README.md` 목록·구조·`## 전체 설치`에 반영한다.

## 장비명·문서 규칙

- 장비명은 모델명을 우선하고(`ct1102`, `ki1100`, `gmk87`), 없으면 역할·종류로 짓는다(`pi4-display`, `ds218plus`). 영문 소문자·숫자·하이픈만 쓰고, 추정 모델명은 장비 `README.md`에 미확인으로 명시한다.
- **설치 위치 명시**: 장비 문서에 다른 장비에 설치한 구성 요소를 적을 때는 설치한 장비를 절 제목과 첫 줄에 명시하고, 이 장비에 설치한 것처럼 읽히지 않게 한다.
- **장비 사양 출처**: 장비 사양 조사는 공식 페이지(제조사·판매사 공식 안내)만 사용해 기록하고, 비공식 자료 기반 항목은 지시자에게 보고하되 기록은 보류한다.

## 셋업·검증

- 장비 작업 방식·셋업 모듈·Linux 공통 모듈·예외는 [device-and-setup.md](../.silent/rules/device-and-setup.md)와 [device-setup 스킬](../.agents/skills/device-setup/SKILL.md)을 따른다.
