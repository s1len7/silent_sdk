# 에이전트 스케줄러 코드리뷰

Muse의 Slack 확인 일정 구조를 Pickle과 함께 검토하는 폴더다.
실행 엔진 코드는 공개되지 않아, 일정 정의와 수도코드로 구조를 검토한다.

## 파일

- `muse-current-scheduler.md`: 현재 Slack 확인 일정의 정의와 본문
- `pickle-slack-polling.md`: 현재 구조와 워커 분리안의 수도코드

## 검토 주제

1. 긴 작업이 다음 확인을 늦추는 문제
2. 디스패처와 워커 분리
3. 음성 릴레이 우선 레인
4. 작업 키로 중복 실행 방지

## 관련 문서

- [muse-current-scheduler.md](muse-current-scheduler.md)
- [pickle-slack-polling.md](pickle-slack-polling.md)
