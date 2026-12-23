// silent_sdk CI 실패 알림 중 보관 기간이 지난 메일을 휴지통으로 보냅니다.
// 처음 한 번 setup()을 실행하면 매일 트리거가 걸립니다.
// 보관 기간(일): 이 일수보다 오래된 CI 실패 메일을 휴지통으로 보냅니다. 예: 1이면 하루 지난 메일, 7이면 7일 지난 메일.
const RETENTION_DAYS = 1;
// 실행 시각(시, 0~23): 매일 이 시각쯤 자동 실행됩니다. 바꾸면 setup()을 다시 실행해야 트리거가 교체됩니다.
const RUN_HOUR = 3;
const QUERY = 'subject:"Run failed: static-checks" s1len7/silent_sdk older_than:' + RETENTION_DAYS + 'd -in:trash';

function trashOldCiMail() {
  let total = 0;
  let threads = GmailApp.search(QUERY, 0, 100);
  while (threads.length > 0) {
    GmailApp.moveThreadsToTrash(threads);
    total += threads.length;
    threads = GmailApp.search(QUERY, 0, 100);
  }
  console.log(total + ' threads moved to Trash');
}

function setup() {
  ScriptApp.getProjectTriggers()
    .filter(function (t) { return t.getHandlerFunction() === 'trashOldCiMail'; })
    .forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('trashOldCiMail').timeBased().everyDays(1).atHour(RUN_HOUR).create();
  trashOldCiMail();
}
