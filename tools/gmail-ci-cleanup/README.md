# gmail-ci-cleanup

Gmail에 오는 silent_sdk CI 실패 알림 중 하루 지난 메일을 매일 휴지통으로 보내는 Google Apps Script입니다.

## 설치

1. [Apps Script](https://script.google.com)에서 새 프로젝트를 만듭니다.
2. 기본 코드를 지우고 `Code.gs` 내용을 붙여넣습니다.
3. 함수 목록에서 `setup`을 골라 실행합니다. 처음 한 번 Gmail 권한 승인이 필요합니다.
4. 실행 즉시 하루 지난 메일이 휴지통으로 가고, 이후 매일 새벽 3시쯤 자동 실행됩니다.

## 동작

- 대상: 제목에 `Run failed: static-checks`가 있고 `s1len7/silent_sdk` 알림이며 하루 지난 메일
- 휴지통으로만 보내므로 30일 안에 복구할 수 있습니다.
- 조건을 바꾸려면 `Code.gs`의 `QUERY`를 고치고 다시 붙여넣습니다.
