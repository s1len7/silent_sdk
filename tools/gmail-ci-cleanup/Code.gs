// silent_sdk CI 실패 알림 중 하루 지난 메일을 휴지통으로 보냅니다.
// 처음 한 번 setup()을 실행하면 매일 트리거가 걸립니다.
const QUERY = 'subject:"Run failed: static-checks" s1len7/silent_sdk older_than:1d -in:trash';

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
  ScriptApp.newTrigger('trashOldCiMail').timeBased().everyDays(1).atHour(3).create();
  trashOldCiMail();
}
