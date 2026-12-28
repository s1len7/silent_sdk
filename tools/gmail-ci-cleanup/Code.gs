// ============================================================
// gmail-ci-cleanup
// ------------------------------------------------------------
// 하는 일:
//   1. silent_sdk CI 실패 알림 메일이 1시간 지나면 휴지통으로 보냅니다.
//   2. 휴지통에 간 CI 실패 메일은 1일 더 지나면 영구 삭제합니다.
//   3. 스팸함에 있는 메일 중 제목이 "We've Blocked Your Account!"로
//      시작하는 피싱 메일을 영구 삭제합니다.
//
// 사용법:
//   처음 한 번만 setup()을 실행하면 됩니다.
//   그러면 1시간마다 자동으로 돌아갑니다.
//   단, 영구 삭제(2번, 3번)는 Apps Script 프로젝트에서
//   Gmail 고급 서비스를 켜야 동작합니다. (README 참고)
//
// 주의:
//   1번은 휴지통으로 보내는 것이라 되살릴 수 있습니다.
//   2번과 3번은 영구 삭제라 되살릴 수 없습니다.
//
// 시간 계산에 대해:
//   Gmail은 "휴지통에 들어간 시각"을 알려 주지 않습니다.
//   그래서 2번은 메일이 온 시각을 기준으로 계산합니다.
//   메일 온 지 1시간 뒤 휴지통으로 가고, 거기서 1일이 지나면
//   메일 온 지 25시간째에 영구 삭제됩니다.
// ============================================================

// ------------------------------------------------------------
// 바꿀 수 있는 값들입니다.
// ------------------------------------------------------------

// CI 실패 메일을 받은함(휴지통 아님)에 두는 시간(시간 단위)입니다.
// 예: 1이면 메일이 온 지 1시간 지나면 휴지통으로 보냅니다.
const RETENTION_HOURS = 1;

// CI 실패 메일을 휴지통에 두는 기간(일 단위)입니다.
// 예: 1이면 휴지통에 간 지 1일 지나면 영구 삭제합니다.
// 실제로는 메일이 온 지 (RETENTION_HOURS + 이 값 × 24)시간째에 지워집니다.
const TRASH_RETENTION_DAYS = 1;

// 자동 실행 간격(시간 단위)입니다.
// 예: 1이면 1시간마다 돕니다. 1시간 조건을 지키려면 간격도 1시간이어야 합니다.
// 이 값을 바꿨으면 setup()을 다시 실행해야 새 간격으로 바뀝니다.
const RUN_EVERY_HOURS = 1;

// ------------------------------------------------------------
// CI 실패 메일을 찾는 검색어입니다.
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
//   -in:trash / in:trash
//     → 휴지통에 없는 메일만 / 휴지통에 있는 메일만
//
// 시간 조건(1시간, 1일)은 검색어에 넣지 않습니다.
// Gmail 검색의 older_than은 일 단위까지만 정확해서,
// 시간은 아래 코드에서 메일 날짜를 보고 직접 판단합니다.
// ------------------------------------------------------------
const QUERY = 'subject:"Run failed: static-checks" s1len7/silent_sdk -in:trash';
const TRASH_QUERY = 'subject:"Run failed: static-checks" s1len7/silent_sdk in:trash';

// ------------------------------------------------------------
// 스팸함에서 영구 삭제할 메일의 제목 앞부분입니다.
// 제목이 이 문구로 시작하면 삭제 대상입니다. 대소문자는 가리지 않습니다.
// 예: "We've Blocked Your Account! Your photos and videos will be..."
//     "We've blocked your account! 🚫 Your photos and videos..."
// ------------------------------------------------------------
const SPAM_SUBJECT_PREFIX = "We've Blocked Your Account!";

// 스팸함에서 위 제목이 들어간 메일을 찾는 검색어입니다.
// Gmail 검색은 "제목이 ~로 시작"을 정확히 거르지 못하므로,
// 여기서는 후보만 찾고 실제 앞부분 대조는 아래 코드에서 합니다.
const SPAM_QUERY = 'in:spam subject:"' + SPAM_SUBJECT_PREFIX + '"';

// ------------------------------------------------------------
// 자동 실행되는 입구 함수입니다.
// setup()이 마지막에 부르는 것도 이 함수입니다.
// 이름은 기존 예약(트리거)이 이 이름을 부르고 있어서 바꾸지 않습니다.
//
// 하는 일은 세 가지입니다.
//   1. 1시간 지난 CI 실패 메일을 휴지통으로 보냅니다.
//   2. 휴지통에서 1일 지난 CI 실패 메일을 영구 삭제합니다.
//   3. 스팸함의 피싱 메일을 영구 삭제합니다.
// 영구 삭제가 실패해도 1번은 이미 끝난 뒤라 영향을 받지 않습니다.
// ------------------------------------------------------------
function trashOldCiMail() {
  cleanOldCiMail();

  try {
    deleteOldCiMailInTrash();
  } catch (e) {
    // Gmail 고급 서비스를 아직 안 켰으면 여기서 실패합니다.
    // 조용히 넘기지 않고 실행 로그에 이유를 남깁니다.
    console.log('Trash cleanup failed: ' + e.message);
  }

  try {
    deleteBlockedAccountSpam();
  } catch (e) {
    console.log('Spam cleanup failed: ' + e.message);
  }
}

// ------------------------------------------------------------
// 검색 결과 전체를 100개씩 페이지를 넘기며 가져오는 도우미 함수입니다.
// 한 번에 100개까지만 가져오는 것은 Apps Script 제한 때문입니다.
// ------------------------------------------------------------
function searchAllThreads(query) {
  const all = [];
  let start = 0;

  while (true) {
    const threads = GmailApp.search(query, start, 100);
    if (threads.length === 0) break;
    threads.forEach(function (thread) { all.push(thread); });
    if (threads.length < 100) break;
    start += 100;
  }

  return all;
}


// ------------------------------------------------------------
// Gmail 고급 서비스가 켜져 있는지 확인하는 도우미 함수입니다.
// 안 켜져 있으면 이유를 알려 주는 오류를 냅니다.
// ------------------------------------------------------------
function requireGmailService() {
  if (typeof Gmail === 'undefined') {
    throw new Error('Gmail advanced service is not enabled. Add Gmail API in Services.');
  }
}

// ------------------------------------------------------------
// 1시간 지난 CI 실패 메일을 휴지통으로 보내는 함수입니다.
//
// 판단 기준은 메일 묶음(스레드)의 마지막 메일 날짜입니다.
// 스레드란 같은 제목으로 이어진 메일들을 하나로 묶은 단위입니다.
// ------------------------------------------------------------
function cleanOldCiMail() {
  // 이 시각보다 오래된 메일이 대상입니다. (지금 - 1시간)
  const cutoff = Date.now() - RETENTION_HOURS * 60 * 60 * 1000;

  const targets = searchAllThreads(QUERY).filter(function (thread) {
    return thread.getLastMessageDate().getTime() < cutoff;
  });

  if (targets.length > 0) {
    GmailApp.moveThreadsToTrash(targets);
  }

  // Apps Script 실행 로그에 몇 개를 보냈는지 남깁니다.
  // 나중에 "제대로 돌았나?" 확인할 때 보는 기록입니다.
  console.log(targets.length + ' threads moved to Trash');
}

// ------------------------------------------------------------
// 휴지통에서 1일 지난 CI 실패 메일을 영구 삭제하는 함수입니다.
//
// 휴지통에 들어간 시각은 알 수 없으므로 메일이 온 시각으로 계산합니다.
// 메일 온 지 1시간 뒤 휴지통으로 갔으니, 거기서 1일이 지나면
// 메일 온 지 25시간째입니다. 그보다 오래된 메일을 지웁니다.
//
// 영구 삭제는 GmailApp으로는 안 되고, Gmail 고급 서비스가 필요합니다.
//   Gmail.Users.Messages.remove('me', 메일ID)
//     → 'me'는 내 계정, remove가 영구 삭제입니다.
//       (delete라는 이름은 자바스크립트 예약어라 remove로 바꿔 둔 것입니다)
//
// 메일 한 통이 실패해도 나머지는 계속 지웁니다.
// ------------------------------------------------------------
function deleteOldCiMailInTrash() {
  requireGmailService();
  const keepHours = RETENTION_HOURS + TRASH_RETENTION_DAYS * 24;
  const cutoff = Date.now() - keepHours * 60 * 60 * 1000;
  let total = 0;

  searchAllThreads(TRASH_QUERY).forEach(function (thread) {
    thread.getMessages().forEach(function (message) {
      if (message.getDate().getTime() >= cutoff) return;
      try {
        Gmail.Users.Messages.remove('me', message.getId());
        total += 1;
      } catch (e) {
        console.log('Failed to delete trashed CI message: ' + e.message);
      }
    });
  });

  console.log(total + ' trashed CI messages permanently deleted');
  return total;
}

// ------------------------------------------------------------
// 스팸함에서 삭제 대상 메일을 찾는 함수입니다.
//
// Gmail 검색으로 후보를 찾은 뒤, 제목이 실제로
// SPAM_SUBJECT_PREFIX로 시작하는 메일만 골라냅니다.
// 대소문자는 가리지 않습니다. (전부 소문자로 바꿔서 비교합니다)
//
// 삭제는 메일 묶음(스레드)이 아니라 메일 한 통 단위입니다.
// 같은 묶음에 정상 메일이 섞여 있어도 그 메일은 지우지 않습니다.
// ------------------------------------------------------------
function findBlockedAccountSpam() {
  const prefix = SPAM_SUBJECT_PREFIX.toLowerCase();
  const targets = [];

  searchAllThreads(SPAM_QUERY).forEach(function (thread) {
    thread.getMessages().forEach(function (message) {
      if (message.getSubject().toLowerCase().startsWith(prefix)) {
        targets.push(message);
      }
    });
  });

  return targets;
}

// ------------------------------------------------------------
// 삭제 대상이 몇 개인지 세어 보기만 하는 함수입니다. 지우지 않습니다.
// 처음 켤 때 대상이 맞는지 확인하는 용도입니다.
// Apps Script 화면에서 이 함수를 골라 실행하면 로그에 개수가 나옵니다.
// ------------------------------------------------------------
function previewBlockedAccountSpam() {
  const targets = findBlockedAccountSpam();
  targets.forEach(function (message) {
    console.log('Target: ' + message.getSubject());
  });
  console.log(targets.length + ' spam messages would be permanently deleted');
  return targets.length;
}

// ------------------------------------------------------------
// 스팸함의 피싱 메일을 영구 삭제하는 함수입니다.
// 메일 한 통이 실패해도 나머지는 계속 지웁니다.
// ------------------------------------------------------------
function deleteBlockedAccountSpam() {
  requireGmailService();
  let total = 0;

  findBlockedAccountSpam().forEach(function (message) {
    try {
      Gmail.Users.Messages.remove('me', message.getId());
      total += 1;
    } catch (e) {
      console.log('Failed to delete spam message: ' + e.message);
    }
  });

  console.log(total + ' spam messages permanently deleted');
  return total;
}

// ------------------------------------------------------------
// 처음 한 번만 실행하는 준비 함수입니다.
// 하는 일은 두 가지입니다.
//   1. 1시간마다 자동 실행 예약(트리거)을 겁니다.
//   2. 예약만 하고 끝내지 않고, 지금 바로 한 번 정리합니다.
// ------------------------------------------------------------
function setup() {
  // 이미 걸려 있는 같은 예약이 있으면 먼저 지웁니다.
  // 안 지우면 setup()을 실행할 때마다 예약이 늘어나
  // 같은 정리가 여러 번 돌아갑니다. 예전 매일 예약도 여기서 지워집니다.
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
  //   everyHours(RUN_EVERY_HOURS)  → RUN_EVERY_HOURS시간마다 (예: 1시간마다)
  //   create()                     → 예약 확정
  ScriptApp.newTrigger('trashOldCiMail').timeBased().everyHours(RUN_EVERY_HOURS).create();

  // 예약만 걸어 두고 다음 시간까지 기다리지 않도록, 지금 바로 한 번 정리합니다.
  trashOldCiMail();
}
