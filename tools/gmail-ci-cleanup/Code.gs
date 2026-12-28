// ============================================================
// gmail-ci-cleanup
// ------------------------------------------------------------
// 하는 일:
//   Gmail에 쌓인 silent_sdk CI 실패 알림 메일 중
//   보관 기간이 지난 것만 골라 휴지통으로 보냅니다.
//
// 사용법:
//   처음 한 번만 setup()을 실행하면 됩니다.
//   그러면 매일 정해진 시각에 자동으로 돌아갑니다.
//
// 주의:
//   바로 삭제하는 게 아니라 휴지통으로 보내는 것입니다.
//   Gmail 휴지통에서는 30일 안에 되살릴 수 있습니다.
// ============================================================

// ------------------------------------------------------------
// 바꿀 수 있는 값은 아래 두 개뿐입니다.
// ------------------------------------------------------------

// 보관 기간(일)입니다.
// 예: 1이면 하루 지난 메일, 7이면 7일 지난 메일을 휴지통으로 보냅니다.
const RETENTION_DAYS = 1;

// 매일 자동 실행할 시각(시, 0~23)입니다.
// 예: 3이면 새벽 3시쯤 실행됩니다. 정확히 3시 정각은 아니고 3시 시간대 어딘가입니다.
// 이 값을 바꿨으면 setup()을 다시 실행해야 새 시각으로 바뀝니다.
const RUN_HOUR = 3;

// ------------------------------------------------------------
// Gmail에서 찾을 메일의 조건(검색어)입니다.
// Gmail 검색창에 그대로 넣어도 같은 결과가 나옵니다.
//
//   subject:"Run failed: static-checks"
//     → 제목에 "Run failed: static-checks"가 들어간 메일
//       (GitHub Actions의 static-checks 검사가 실패했다는 알림)
//
//   s1len7/silent_sdk
//     → silent_sdk 저장소 이름이 들어간 메일
//       (다른 저장소의 CI 실패 알림은 건드리지 않기 위해서입니다)
//
//   older_than:1d
//     → 보관 기간(위 RETENTION_DAYS)보다 오래된 메일
//       RETENTION_DAYS를 7로 바꾸면 자동으로 older_than:7d가 됩니다.
//
//   -in:trash
//     → 이미 휴지통에 있는 메일은 제외
// ------------------------------------------------------------
const QUERY = 'subject:"Run failed: static-checks" s1len7/silent_sdk older_than:' + RETENTION_DAYS + 'd -in:trash';

// ------------------------------------------------------------
// 실제로 메일을 휴지통으로 보내는 함수입니다.
// 매일 자동 실행되는 것도, setup()이 마지막에 부르는 것도 이 함수입니다.
// ------------------------------------------------------------
function trashOldCiMail() {
  // 지금까지 휴지통으로 보낸 메일 묶음(스레드)의 개수입니다.
  // 스레드란 같은 제목으로 이어진 메일들을 하나로 묶은 단위입니다.
  let total = 0;

  // 위 조건에 맞는 메일을 처음부터 최대 100개까지 찾습니다.
  // 한 번에 100개까지만 가져오는 이유는 Apps Script 제한 때문입니다.
  let threads = GmailApp.search(QUERY, 0, 100);

  // 찾은 메일이 하나라도 남아 있는 동안 반복합니다.
  // 100개를 넘게 쌓여 있어도, 보낸 뒤 다시 찾으면 다음 100개가 나오므로
  // 결국 전부 처리됩니다. 남은 메일이 0개가 되면 반복이 끝납니다.
  while (threads.length > 0) {
    // 찾은 메일들을 한꺼번에 휴지통으로 보냅니다.
    GmailApp.moveThreadsToTrash(threads);

    // 보낸 개수를 누적합니다. (예: 100개 보냈으면 total에 100을 더합니다)
    total += threads.length;

    // 다음 묶음을 다시 찾습니다.
    // 방금 보낸 메일은 휴지통에 있어 검색에서 빠지므로, 남은 메일만 나옵니다.
    threads = GmailApp.search(QUERY, 0, 100);
  }

  // Apps Script 실행 로그에 몇 개를 보냈는지 남깁니다.
  // 나중에 "제대로 돌았나?" 확인할 때 보는 기록입니다.
  console.log(total + ' threads moved to Trash');
}

// ------------------------------------------------------------
// 처음 한 번만 실행하는 준비 함수입니다.
// 하는 일은 두 가지입니다.
//   1. 매일 자동 실행 예약(트리거)을 겁니다.
//   2. 예약만 하고 끝내지 않고, 지금 바로 한 번 정리합니다.
// ------------------------------------------------------------
function setup() {
  // 이미 걸려 있는 같은 예약이 있으면 먼저 지웁니다.
  // 안 지우면 setup()을 실행할 때마다 예약이 늘어나
  // 같은 정리가 하루에 여러 번 돌아갑니다.
  //
  //   getProjectTriggers()  → 이 프로젝트의 예약 목록을 가져옵니다.
  //   filter(...)           → 그중 trashOldCiMail을 부르는 예약만 고릅니다.
  //   forEach(...)          → 고른 예약을 하나씩 지웁니다.
  ScriptApp.getProjectTriggers()
    .filter(function (t) { return t.getHandlerFunction() === 'trashOldCiMail'; })
    .forEach(function (t) { ScriptApp.deleteTrigger(t); });

  // 새 예약을 겁니다.
  //   newTrigger('trashOldCiMail') → trashOldCiMail 함수를 부르는 예약
  //   timeBased()                  → 시각 기준 예약
  //   everyDays(1)                 → 매일
  //   atHour(RUN_HOUR)             → RUN_HOUR 시각쯤 (예: 새벽 3시쯤)
  //   create()                     → 예약 확정
  ScriptApp.newTrigger('trashOldCiMail').timeBased().everyDays(1).atHour(RUN_HOUR).create();

  // 예약만 걸어 두고 내일까지 기다리지 않도록, 지금 바로 한 번 정리합니다.
  trashOldCiMail();
}
