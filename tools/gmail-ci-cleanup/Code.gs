// ============================================================
// gmail-ci-cleanup
// ------------------------------------------------------------
// 하는 일:
//   1. silent_sdk CI 실패 알림 메일이 1시간 지나면 휴지통으로 보냅니다.
//   2. 휴지통에 간 CI 실패 메일은 1일 더 지나면 영구 삭제합니다.
//   3. 스팸함에 있는 메일 중 제목이 "We've Blocked Your Account!"로
//      시작하는 피싱 메일을 영구 삭제합니다.
//   4. 새로 오는 광고·뉴스레터·제품 소식 메일에 수신거부 기능이 있으면
//      자동으로 수신거부합니다. 목적별 선택 페이지에서는 모든 목적을 끕니다.
//      GitHub·보안·계정 알림과 약관·개인정보 안내는 제외합니다.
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
// 하는 일은 네 가지입니다.
//   1. 1시간 지난 CI 실패 메일을 휴지통으로 보냅니다.
//   2. 휴지통에서 1일 지난 CI 실패 메일을 영구 삭제합니다.
//   3. 스팸함의 피싱 메일을 영구 삭제합니다.
//   4. 새로 온 광고·소식 메일을 자동 수신거부합니다.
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

  try {
    autoUnsubscribe();
  } catch (e) {
    console.log('Auto unsubscribe failed: ' + e.message);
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
// 하는 일은 세 가지입니다.
//   1. 1시간마다 자동 실행 예약(트리거)을 겁니다.
//   2. 자동 수신거부 시작 시각을 처음 한 번 기록합니다.
//   3. 예약만 하고 끝내지 않고, 지금 바로 한 번 정리합니다.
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

  // 수신거부는 setup()을 처음 실행한 뒤에 오는 메일부터 처리합니다.
  // 과거 메일을 거슬러 올라가 처리하지 않기 위해 시작 시각을 기록합니다.
  // setup()을 다시 실행해도 시작 시각은 바뀌지 않습니다.
  initUnsubscribeStart();

  // 예약만 걸어 두고 다음 시간까지 기다리지 않도록, 지금 바로 한 번 정리합니다.
  trashOldCiMail();
}

// ============================================================
// 광고·소식 메일 자동 수신거부
// ------------------------------------------------------------
// 대상은 새로 오는 광고·뉴스레터·제품 소식 메일뿐입니다.
// GitHub 알림, 보안·계정 알림, 이용약관·개인정보 안내,
// 결제·주문·배송 같은 거래 메일은 제외합니다.
//
// 처리 순서는 이렇습니다.
//   1. 메일 헤더의 List-Unsubscribe를 먼저 봅니다.
//   2. 없으면 본문의 수신거부·Unsubscribe 링크를 찾습니다.
//   3. 원클릭 수신거부(RFC 8058)를 지원하면 표준 방식으로 보냅니다.
//   4. 목적별 선택 페이지가 나오면 모든 목적을 끄고 제출합니다.
//   5. 로그인·비밀번호·결제·개인정보 입력을 요구하면 제출하지 않습니다.
//
// 안전 조건:
//   - DKIM 인증을 통과하고 발신 도메인과 정렬된 메일만 처리합니다.
//   - DMARC 결과가 있으면 통과하고 정렬된 경우만 처리합니다.
//   - 스팸함·휴지통 메일은 처리하지 않습니다.
//     스팸 메일의 수신거부 링크를 누르면 주소가 살아 있다고
//     알려 주는 꼴이 될 수 있기 때문입니다.
//   - https 링크만 엽니다. http로 내려가는 이동은 따라가지 않습니다.
//
// 처음 켤 때는 previewUnsubscribe()를 먼저 실행해 보세요.
// 실제로 수신거부하지 않고, 최근 메일 중 무엇이 대상이고
// 무엇이 왜 제외되는지 로그로만 보여 줍니다.
// ============================================================

// 자동 수신거부를 켜고 끄는 값입니다. false면 이 기능만 멈춥니다.
const UNSUBSCRIBE_ENABLED = true;

// 한 번 실행할 때 처리할 메일 수의 상한입니다.
// 메일이 한꺼번에 몰려도 실행 시간 제한에 걸리지 않게 합니다.
const UNSUBSCRIBE_MAX_PER_RUN = 50;

// previewUnsubscribe()가 거슬러 보는 기간(일 단위)입니다.
const UNSUBSCRIBE_PREVIEW_DAYS = 7;

// 무조건 제외하는 발신 도메인입니다.
// GitHub 알림과 Google 계정 알림에도 원클릭 수신거부 헤더가
// 붙어 있어서, 제외하지 않으면 이 알림들까지 끊깁니다.
const UNSUBSCRIBE_EXCLUDED_DOMAINS = ['github.com', 'google.com'];

// 제목에 이 말이 들어가면 제외합니다. 보안·계정·약관·거래 메일입니다.
// 본문으로 판단하지 않는 이유는 광고 메일 본문에도
// 개인정보처리방침 같은 말이 흔히 들어가기 때문입니다.
const UNSUBSCRIBE_EXCLUDED_SUBJECT_KEYWORDS = [
  '보안', '로그인', '접속', '인증번호', '인증 코드', '비밀번호', '계정',
  '약관', '개인정보', '결제', '영수증', '주문', '배송', '예약', '항공권',
  '청구', '명세서', '거래', '승인 내역', '입출금', '잔액', '만료', '갱신',
  'security', 'sign-in', 'sign in', 'login', 'verification code',
  'password', 'terms', 'privacy', 'account', 'billing', 'renewal',
  'expires', 'receipt', 'order', 'shipping', 'delivered', 'shipment',
  'package', 'reservation', 'booking', 'ticket', 'invoice', 'payment',
  'statement', 'balance', 'transaction'
];

// 제목에 이 말이 있으면 광고·소식 메일로 봅니다.
// 업데이트·소셜 분류만으로는 대상이 되지 않습니다.
// 그 분류에는 계정·거래 알림도 섞여 있기 때문입니다.
const UNSUBSCRIBE_MARKETING_SUBJECT_KEYWORDS = [
  '광고', '뉴스레터', '소식', '혜택', '할인', '이벤트', '프로모션',
  'newsletter', 'promotion', 'discount', 'offer', 'sale',
  "what's new", 'new features'
];

// 처리 기록을 보관하는 기간(일 단위)입니다.
// 같은 메일과 같은 수신거부 링크를 반복 처리하지 않기 위한 기록입니다.
const UNSUBSCRIBE_RECORD_DAYS = 90;

// ------------------------------------------------------------
// 수신거부 시작 시각을 처음 한 번만 기록합니다.
// 이 시각보다 먼저 온 메일은 처리하지 않습니다.
// ------------------------------------------------------------
function initUnsubscribeStart() {
  const props = PropertiesService.getScriptProperties();
  if (!props.getProperty('UNSUB_START_MS')) {
    const now = String(Date.now());
    props.setProperty('UNSUB_START_MS', now);
    props.setProperty('UNSUB_WATERMARK_MS', now);
    console.log('Auto unsubscribe starts from now; older mail is not processed');
  }
}

// ------------------------------------------------------------
// 수신거부 시작 시각을 지금으로 다시 잡습니다.
// 잘못 켰다가 처음부터 다시 시작하고 싶을 때만 실행하세요.
// 처리 기록도 함께 지웁니다.
// ------------------------------------------------------------
function restartUnsubscribeFromNow() {
  const props = PropertiesService.getScriptProperties();
  const now = String(Date.now());
  props.setProperty('UNSUB_START_MS', now);
  props.setProperty('UNSUB_WATERMARK_MS', now);
  Object.keys(props.getProperties()).forEach(function (key) {
    if (key.indexOf('unsub:') === 0) props.deleteProperty(key);
  });
  console.log('Auto unsubscribe restarted from now');
}

// ------------------------------------------------------------
// 최근 메일을 실제로 처리하지 않고 대상·제외 판정만 로그로 보여 줍니다.
// 처음 켜기 전에 대상이 맞는지 확인하는 용도입니다.
// ------------------------------------------------------------
function previewUnsubscribe() {
  requireGmailService();
  const query = 'in:inbox newer_than:' + UNSUBSCRIBE_PREVIEW_DAYS + 'd';
  const collected = collectInboxMessages(query, 200);
  const counts = {};

  collected.items.forEach(function (item) {
   try {
    const meta = getMessageMeta(item.id);
    if (!meta) return;
    const verdict = classifyUnsubscribe(meta, true);
    counts[verdict.reason] = (counts[verdict.reason] || 0) + 1;
    console.log(
      (verdict.action === 'target' ? 'TARGET ' : 'SKIP   ') +
      verdict.reason + ' | ' + meta.fromDomain + ' | ' + meta.subject
    );
   } catch (e) {
    counts.error = (counts.error || 0) + 1;
    console.log('SKIP    error | ' + e.message);
   }
  });

  console.log('Preview only, nothing was unsubscribed: ' + JSON.stringify(counts));
  return counts;
}

// ------------------------------------------------------------
// 새로 온 광고·소식 메일을 찾아 수신거부하는 입구 함수입니다.
// trashOldCiMail()이 1시간마다 부릅니다.
// ------------------------------------------------------------
function autoUnsubscribe() {
  if (!UNSUBSCRIBE_ENABLED) return;

  const props = PropertiesService.getScriptProperties();
  // 시작 시각은 setup()에서만 기록합니다.
  // 코드를 붙여넣은 뒤 확인 전에 기존 예약이 돌아도
  // 확인 없이 자동 수신거부가 켜지지 않게 하기 위해서입니다.
  if (!props.getProperty('UNSUB_START_MS')) {
    console.log('Auto unsubscribe not enabled yet: run setup() first');
    return;
  }

  const lock = LockService.getScriptLock();
  if (!lock.tryLock(10000)) {
    console.log('Auto unsubscribe skipped: another run is in progress');
    return;
  }

  try {
    requireGmailService();
    pruneUnsubscribeRecords(props);

    const startMs = Number(props.getProperty('UNSUB_START_MS'));
    const watermarkMs = Number(props.getProperty('UNSUB_WATERMARK_MS') || startMs);
    const runStartMs = Date.now();
    const counts = {};
    let processed = 0;

    // 지난 실행에서 실패해 재시도 시각이 된 메일을 먼저 처리합니다.
    const retryIds = Object.keys(props.getProperties())
      .filter(function (key) { return key.indexOf('unsub:retry:') === 0; })
      .map(function (key) { return key.slice('unsub:retry:'.length); });
    for (let r = 0; r < retryIds.length && processed < UNSUBSCRIBE_MAX_PER_RUN; r++) {
      const record = parseRetryRecord(props.getProperty('unsub:retry:' + retryIds[r]));
      if (!record || record.nextMs > runStartMs) continue;
      const outcome = runUnsubscribeAttempt(props, retryIds[r], record.attempts);
      counts[outcome] = (counts[outcome] || 0) + 1;
      processed += 1;
    }

    // Gmail 검색에 늦게 잡히는 메일을 놓치지 않도록 2시간 겹쳐 찾습니다.
    // 시작 시각보다 먼저 온 메일은 날짜로 걸러 냅니다.
    const searchAfterSec = Math.floor((watermarkMs - 2 * 60 * 60 * 1000) / 1000);
    const collected = collectInboxMessages('in:inbox after:' + searchAfterSec, 500);
    const candidates = collected.items
      .filter(function (item) { return item.dateMs >= startMs; })
      .sort(function (a, b) { return a.dateMs - b.dateMs; });

    let lastProcessedMs = watermarkMs;
    let capped = collected.truncated;

    for (let i = 0; i < candidates.length; i++) {
      const item = candidates[i];
      if (props.getProperty('unsub:msg:' + item.id)) continue;
      if (props.getProperty('unsub:retry:' + item.id)) continue;
      if (processed >= UNSUBSCRIBE_MAX_PER_RUN) { capped = true; break; }

      const outcome = runUnsubscribeAttempt(props, item.id, 0);
      counts[outcome] = (counts[outcome] || 0) + 1;
      processed += 1;
      lastProcessedMs = item.dateMs;
    }

    // 상한에 걸려 다 못 봤으면 마지막으로 본 메일 시각까지만 전진합니다.
    // 다음 실행에서 나머지를 이어서 봅니다.
    props.setProperty(
      'UNSUB_WATERMARK_MS',
      String(capped ? Math.max(watermarkMs, lastProcessedMs) : runStartMs)
    );

    console.log('Auto unsubscribe done: ' + JSON.stringify(counts));
  } finally {
    lock.releaseLock();
  }
}

// ------------------------------------------------------------
// 메일 한 통 처리를 시도하고 결과에 따라 기록을 남깁니다.
// 제외 판정 메일은 기록하지 않습니다. 워터마크가 지나가면
// 다시 보지 않으므로 기록할 필요가 없고, 기록만 쌓이기 때문입니다.
// 실패하면 최대 3번까지 간격을 두고 재시도합니다.
// ------------------------------------------------------------
function runUnsubscribeAttempt(props, messageId, attemptsSoFar) {
  let outcome;
  try {
    outcome = processUnsubscribeMessage(messageId);
  } catch (e) {
    outcome = 'failed:' + e.message;
  }

  if (outcome.indexOf('skip:') === 0 || outcome.indexOf('accepted') === 0) {
    props.deleteProperty('unsub:retry:' + messageId);
    if (outcome.indexOf('accepted') === 0) {
      props.setProperty('unsub:msg:' + messageId, String(Date.now()));
    }
    return outcome;
  }

  const attempts = attemptsSoFar + 1;
  if (attempts >= 3) {
    props.deleteProperty('unsub:retry:' + messageId);
    props.setProperty('unsub:msg:' + messageId, String(Date.now()));
    return outcome + ':gave-up';
  }
  const delayMs = attempts === 1 ? 60 * 60 * 1000 : 6 * 60 * 60 * 1000;
  props.setProperty(
    'unsub:retry:' + messageId,
    attempts + ':' + (Date.now() + delayMs)
  );
  return outcome + ':retry-' + attempts;
}

function parseRetryRecord(value) {
  const match = String(value || '').match(/^(\d+):(\d+)$/);
  if (!match) return null;
  return { attempts: Number(match[1]), nextMs: Number(match[2]) };
}

// ------------------------------------------------------------
// 검색 결과 스레드에서 메일 한 통씩의 ID와 날짜를 모읍니다.
// ------------------------------------------------------------
function collectInboxMessages(query, maxMessages) {
  const items = [];
  let truncated = false;
  let start = 0;

  while (items.length < maxMessages) {
    const threads = GmailApp.search(query, start, 100);
    if (threads.length === 0) break;

    for (let t = 0; t < threads.length; t++) {
      const messages = threads[t].getMessages();
      for (let m = 0; m < messages.length; m++) {
        if (items.length >= maxMessages) { truncated = true; break; }
        items.push({ id: messages[m].getId(), dateMs: messages[m].getDate().getTime() });
      }
      if (truncated) break;
    }
    if (truncated || threads.length < 100) break;
    start += 100;
    if (items.length >= maxMessages) truncated = true;
  }
  return { items: items, truncated: truncated };
}

// ------------------------------------------------------------
// Gmail 고급 서비스로 메일 헤더와 분류 라벨을 가져옵니다.
// 본문은 가져오지 않습니다. 본문 링크가 필요할 때만 따로 읽습니다.
// ------------------------------------------------------------
function getMessageMeta(messageId) {
  const res = Gmail.Users.Messages.get('me', messageId, {
    format: 'metadata',
    metadataHeaders: [
      'From', 'Subject', 'List-Unsubscribe', 'List-Unsubscribe-Post',
      'List-Id', 'Authentication-Results', 'DKIM-Signature'
    ]
  });
  if (!res || !res.payload) return null;

  const headers = {};
  (res.payload.headers || []).forEach(function (h) {
    const name = h.name.toLowerCase();
    if (!headers[name]) headers[name] = [];
    headers[name].push(h.value);
  });

  const from = (headers['from'] || [''])[0];
  return {
    id: messageId,
    labelIds: res.labelIds || [],
    from: from,
    fromDomain: parseFromDomain(from),
    subject: (headers['subject'] || [''])[0],
    listUnsubscribe: (headers['list-unsubscribe'] || []).join(','),
    listUnsubscribePost: (headers['list-unsubscribe-post'] || []).join(','),
    listId: (headers['list-id'] || [''])[0],
    authResults: headers['authentication-results'] || [],
    dkimSignatures: headers['dkim-signature'] || []
  };
}

// ------------------------------------------------------------
// 메일 한 통을 판정하고, 대상이면 수신거부를 실행합니다.
// 결과는 로그 집계용 짧은 문자열로 돌려줍니다.
// ------------------------------------------------------------
function processUnsubscribeMessage(messageId) {
  const meta = getMessageMeta(messageId);
  if (!meta) return 'meta-missing';

  const verdict = classifyUnsubscribe(meta, true);
  if (verdict.action !== 'target') return 'skip:' + verdict.reason;

  const props = PropertiesService.getScriptProperties();
  const linkKey = 'unsub:link:' + sha256Hex(verdict.mechanism.url || verdict.mechanism.mailto);
  if (props.getProperty(linkKey)) return 'skip:already-done';

  const result = executeUnsubscribe(verdict.mechanism);
  console.log(
    'Unsubscribe ' + result + ' | ' + meta.fromDomain + ' | ' + meta.subject
  );
  if (result.indexOf('accepted') === 0) {
    props.setProperty(linkKey, String(Date.now()));
  }
  return result;
}

// ------------------------------------------------------------
// 오래된 처리 기록을 지웁니다.
// ------------------------------------------------------------
function pruneUnsubscribeRecords(props) {
  const now = Date.now();
  const all = props.getProperties();
  Object.keys(all).forEach(function (key) {
    // 메일 기록은 30일, 링크 기록은 UNSUBSCRIBE_RECORD_DAYS일 보관합니다.
    // 재시도 기록은 값이 "횟수:시각" 형식이라 여기서 지우지 않습니다.
    let keepDays = 0;
    if (key.indexOf('unsub:msg:') === 0) keepDays = 30;
    if (key.indexOf('unsub:link:') === 0) keepDays = UNSUBSCRIBE_RECORD_DAYS;
    if (keepDays && Number(all[key]) < now - keepDays * 24 * 60 * 60 * 1000) {
      props.deleteProperty(key);
    }
  });
}

function sha256Hex(text) {
  const bytes = Utilities.computeDigest(
    Utilities.DigestAlgorithm.SHA_256, text, Utilities.Charset.UTF_8
  );
  return bytes.map(function (b) {
    return ('0' + (b & 0xff).toString(16)).slice(-2);
  }).join('');
}

// ------------------------------------------------------------
// 메일이 자동 수신거부 대상인지 판정합니다.
//
// 대상이 되려면 아래를 모두 만족해야 합니다.
//   1. 스팸함·휴지통이 아닐 것
//   2. 제외 도메인(GitHub·Google)이 아닐 것
//   3. 제목이 보안·계정·약관·거래 메일이 아닐 것
//   4. DKIM·DMARC 인증을 통과하고 발신 도메인과 정렬될 것
//   5. 광고·소식 메일일 것
//      (프로모션 분류, 또는 제목에 광고·뉴스레터·소식 표기.
//       업데이트·소셜 분류만으로는 대상이 되지 않습니다)
//   6. 수신거부 수단이 있을 것 (헤더 링크, 본문 링크, mailto 중 하나)
//
// allowBody가 true면 헤더에 수단이 없을 때 본문 링크까지 찾습니다.
// ------------------------------------------------------------
function classifyUnsubscribe(meta, allowBody) {
  const labels = meta.labelIds || [];
  if (labels.indexOf('SPAM') >= 0 || labels.indexOf('TRASH') >= 0) {
    return { action: 'skip', reason: 'spam-or-trash' };
  }
  if (!meta.fromDomain) return { action: 'skip', reason: 'no-from-domain' };

  const excludedDomain = UNSUBSCRIBE_EXCLUDED_DOMAINS.some(function (domain) {
    return meta.fromDomain === domain || meta.fromDomain.endsWith('.' + domain);
  });
  if (excludedDomain) return { action: 'skip', reason: 'excluded-domain' };

  const subjectLower = (meta.subject || '').toLowerCase();
  const excludedKeyword = UNSUBSCRIBE_EXCLUDED_SUBJECT_KEYWORDS.some(function (keyword) {
    return subjectLower.indexOf(keyword) >= 0;
  });
  if (excludedKeyword) return { action: 'skip', reason: 'excluded-subject' };

  if (!isAuthenticatedSender(meta)) {
    return { action: 'skip', reason: 'unauthenticated' };
  }

  const mechanism = parseListUnsubscribe(meta);
  const isPromotion = labels.indexOf('CATEGORY_PROMOTIONS') >= 0;
  const hasMarketingSubject = UNSUBSCRIBE_MARKETING_SUBJECT_KEYWORDS
    .some(function (keyword) { return subjectLower.indexOf(keyword) >= 0; });

  const looksLikeMarketing = isPromotion || hasMarketingSubject;
  if (!looksLikeMarketing) return { action: 'skip', reason: 'not-marketing' };

  if (mechanism) return { action: 'target', reason: 'header', mechanism: mechanism };

  if (allowBody) {
    const bodyLink = findBodyUnsubscribeLink(meta.id);
    if (bodyLink) {
      return {
        action: 'target',
        reason: 'body-link',
        mechanism: { kind: 'page', url: bodyLink }
      };
    }
  }
  return { action: 'skip', reason: 'no-unsubscribe-mechanism' };
}

// ------------------------------------------------------------
// From 헤더에서 발신 도메인을 꺼냅니다.
// 예: "Docker <no-reply@docker.com>" → "docker.com"
// ------------------------------------------------------------
function parseFromDomain(from) {
  // 표시 이름에 가짜 주소가 섞일 수 있으므로 꺾쇠 안 실제 주소를 먼저 봅니다.
  const text = String(from || '');
  const angle = text.match(/<[^<>]*@([A-Za-z0-9.-]+)>/);
  const match = angle || text.match(/@([A-Za-z0-9.-]+)/);
  return match ? match[1].toLowerCase().replace(/\.$/, '') : '';
}

// 도메인의 조직 단위(등록 도메인)를 대략 구합니다.
// 예: mail.docker.com → docker.com, mail.example.co.kr → example.co.kr
function orgDomain(domain) {
  const parts = String(domain || '').toLowerCase().split('.').filter(Boolean);
  if (parts.length <= 2) return parts.join('.');
  const secondLevel = ['co', 'or', 'ne', 'go', 'ac', 'com', 'net', 'org'];
  const last = parts[parts.length - 1];
  const second = parts[parts.length - 2];
  if (last.length === 2 && secondLevel.indexOf(second) >= 0 && parts.length >= 3) {
    return parts.slice(-3).join('.');
  }
  return parts.slice(-2).join('.');
}

function domainsAligned(a, b) {
  return !!a && !!b && orgDomain(a) === orgDomain(b);
}

// ------------------------------------------------------------
// Gmail이 붙인 Authentication-Results로 발신 인증을 확인합니다.
// DKIM 통과 도메인이 From 도메인과 정렬되어야 하고,
// DMARC 결과가 있으면 통과·정렬되어야 합니다.
// ------------------------------------------------------------
function gmailAuthResults(meta) {
  // 발신자가 직접 넣은 가짜 Authentication-Results를 믿으면 안 됩니다.
  // Gmail이 붙인 mx.google.com 결과만 신뢰합니다.
  return (meta.authResults || []).filter(function (value) {
    return /^\s*mx\.google\.com\s*;/i.test(String(value));
  });
}

// Gmail 인증 결과에서 DKIM 통과 서명 목록을 꺼냅니다.
// 각 항목은 서명 도메인(d)과 셀렉터(s)입니다.
function passedDkimSignatures(meta) {
  const passed = [];
  gmailAuthResults(meta).forEach(function (value) {
    const parts = String(value).toLowerCase().match(/dkim=pass[^;]*/g) || [];
    parts.forEach(function (part) {
      const domain = (part.match(/header\.i=@([a-z0-9.-]+)/) || [])[1];
      const selector = (part.match(/header\.s=([a-z0-9._-]+)/) || [])[1];
      if (domain) passed.push({ domain: domain, selector: selector || '' });
    });
  });
  return passed;
}

function isAuthenticatedSender(meta) {
  const dkimAligned = passedDkimSignatures(meta).some(function (sig) {
    return domainsAligned(sig.domain, meta.fromDomain);
  });

  let dmarcSeen = false;
  let dmarcAligned = false;
  gmailAuthResults(meta).forEach(function (value) {
    const text = String(value).toLowerCase();
    if (text.indexOf('dmarc=') >= 0) {
      dmarcSeen = true;
      const part = (text.match(/dmarc=pass[^;]*/) || [])[0];
      if (part) {
        const domain = (part.match(/header\.from=([a-z0-9.-]+)/) || [])[1];
        if (domain && domainsAligned(domain, meta.fromDomain)) dmarcAligned = true;
      }
    }
  });

  return dkimAligned && (!dmarcSeen || dmarcAligned);
}

// ------------------------------------------------------------
// 실제로 DKIM 통과한 서명이 수신거부 헤더까지 덮는지 확인합니다.
// 원클릭 수신거부(RFC 8058)는 From과 두 수신거부 헤더가
// 서명에 포함된 경우에만 표준으로 인정됩니다.
// 서명 헤더만 보고 판단하면 가짜 서명으로 속일 수 있으므로,
// Gmail 인증 결과의 도메인·셀렉터와 대조합니다.
// ------------------------------------------------------------
function dkimCoversUnsubscribe(meta) {
  const passed = passedDkimSignatures(meta);
  return (meta.dkimSignatures || []).some(function (signature) {
    const tags = {};
    String(signature).split(';').forEach(function (piece) {
      const eq = piece.indexOf('=');
      if (eq > 0) {
        tags[piece.slice(0, eq).trim().toLowerCase()] =
          piece.slice(eq + 1).trim().toLowerCase();
      }
    });
    if (!tags.h || !tags.d) return false;

    const isPassedSignature = passed.some(function (sig) {
      return domainsAligned(sig.domain, tags.d) &&
        (!sig.selector || !tags.s || sig.selector === tags.s);
    });
    if (!isPassedSignature) return false;

    const signed = tags.h.split(':').map(function (name) { return name.trim(); });
    return signed.indexOf('from') >= 0 &&
      signed.indexOf('list-unsubscribe') >= 0 &&
      signed.indexOf('list-unsubscribe-post') >= 0;
  });
}

// ------------------------------------------------------------
// List-Unsubscribe 헤더를 해석합니다.
// 예: <https://example.com/unsub/abc>, <mailto:unsub@example.com>
// 원클릭 조건을 만족하면 kind가 'one-click'입니다.
// https 링크만 있으면 kind가 'page'라서 페이지를 열어 처리합니다.
// mailto만 있으면 kind가 'mailto'입니다.
// ------------------------------------------------------------
function parseListUnsubscribe(meta) {
  const entries = [];
  const pattern = /<([^>]+)>/g;
  let match;
  while ((match = pattern.exec(meta.listUnsubscribe || '')) !== null) {
    entries.push(match[1].trim());
  }
  if (entries.length === 0) return null;

  const httpsUrl = entries.filter(function (entry) {
    return /^https:\/\//i.test(entry);
  })[0];
  const mailto = entries.filter(function (entry) {
    return /^mailto:/i.test(entry);
  })[0];

  const oneClickDeclared =
    /list-unsubscribe\s*=\s*one-click/i.test(meta.listUnsubscribePost || '');

  if (httpsUrl && oneClickDeclared && dkimCoversUnsubscribe(meta)) {
    return { kind: 'one-click', url: httpsUrl, fallbackUrl: httpsUrl };
  }
  if (httpsUrl) return { kind: 'page', url: httpsUrl };
  if (mailto) return { kind: 'mailto', mailto: mailto };
  return null;
}

// ------------------------------------------------------------
// 본문 HTML에서 수신거부 링크를 찾습니다.
// 링크 글자가 수신거부·Unsubscribe·수신 설정인 것만 고릅니다.
// ------------------------------------------------------------
function findBodyUnsubscribeLink(messageId) {
  let html = '';
  try {
    html = GmailApp.getMessageById(messageId).getBody() || '';
  } catch (e) {
    return '';
  }
  return extractUnsubscribeLink(html);
}

function extractUnsubscribeLink(html) {
  const pattern = /<a\b[^>]*href\s*=\s*["']([^"']+)["'][^>]*>([\s\S]*?)<\/a>/gi;
  let match;
  let preferenceLink = '';

  while ((match = pattern.exec(html || '')) !== null) {
    const href = decodeHtmlEntities(match[1].trim());
    const text = stripTags(match[2]).replace(/\s+/g, ' ').trim();
    if (!/^https:\/\//i.test(href)) continue;

    if (/수신\s*거부|수신\s*중단|unsubscribe|opt[\s-]?out/i.test(text)) {
      return href;
    }
    if (!preferenceLink &&
        /수신\s*설정|메일\s*설정|manage\s+preferences|email\s+preferences/i.test(text)) {
      preferenceLink = href;
    }
  }
  return preferenceLink;
}

function stripTags(html) {
  return decodeHtmlEntities(String(html || '').replace(/<[^>]*>/g, ' '));
}

function decodeHtmlEntities(text) {
  return String(text || '')
    .replace(/&amp;/gi, '&')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&quot;/gi, '"')
    .replace(/&#39;|&apos;/gi, "'")
    .replace(/&nbsp;/gi, ' ');
}

// ------------------------------------------------------------
// 판정을 통과한 수신거부를 실제로 실행합니다.
// 결과 문자열은 accepted로 시작하면 접수된 것으로 봅니다.
// 발송 측이 접수를 받았다는 뜻이지, 수신거부 완료가
// 확정됐다는 뜻은 아닙니다.
// ------------------------------------------------------------
function executeUnsubscribe(mechanism) {
  try {
    if (mechanism.kind === 'one-click') {
      // 이동(redirect) 응답은 성공으로 보지 않습니다.
      // 로그인 페이지로 이동한 것을 성공으로 기록하면 안 되기 때문입니다.
      const res = fetchHttps(mechanism.url, {
        method: 'post',
        contentType: 'application/x-www-form-urlencoded',
        payload: 'List-Unsubscribe=One-Click',
        followRedirects: false
      });
      if (res.code >= 200 && res.code < 300) return 'accepted:one-click';
      if (res.code >= 300 && res.code < 400 && res.location) {
        return executeUnsubscribePage(res.location);
      }
      // 원클릭이 거절되면 같은 주소를 페이지로 열어 한 번 더 시도합니다.
      return executeUnsubscribePage(mechanism.fallbackUrl);
    }
    if (mechanism.kind === 'page') {
      return executeUnsubscribePage(mechanism.url);
    }
    if (mechanism.kind === 'mailto') {
      return executeUnsubscribeMailto(mechanism.mailto);
    }
    return 'failed:unknown-mechanism';
  } catch (e) {
    return 'failed:' + e.message;
  }
}

// ------------------------------------------------------------
// 수신거부 페이지를 열어 처리합니다.
// 링크를 여는 것만으로 끝나는 경우, 목적 선택 폼이 있는 경우,
// 로그인이나 자바스크립트가 필요해 자동 처리할 수 없는 경우를
// 구분합니다.
// ------------------------------------------------------------
function executeUnsubscribePage(url) {
  const res = fetchHttps(url, { method: 'get' });
  if (res.code < 200 || res.code >= 400) return 'failed:http-' + res.code;

  const html = res.body || '';
  if (isUnsubscribeDoneText(html)) return 'accepted:page-done';

  const forms = parseForms(html, res.finalUrl);
  const candidates = forms.filter(isUnsubscribeFormCandidate);

  if (candidates.length === 0) {
    if (isLoginOrPaymentPage(html)) return 'failed:login-required';
    if (/captcha|로봇이 아닙니다|보안 문자/i.test(html)) return 'failed:captcha';
    if (/checkbox|수신\s*거부할|선택해\s*주세요|select.*preferences/i.test(html)) {
      return 'failed:javascript-required';
    }
    // 수신거부 관련 글자가 있는 페이지에서만 링크 열기로 접수된 것으로 봅니다.
    // 아무 관련 없는 200 페이지를 성공으로 기록하면 안 됩니다.
    if (/not\s+(yet\s+)?unsubscribed|unsubscribe.*(failed|error)|수신\s*거부.*(실패|되지\s*않|안\s*됐|오류)/i
        .test(stripTags(html))) {
      return 'failed:unconfirmed-page';
    }
    if (/수신\s*거부|unsubscribe|opt[\s-]?out/i.test(stripTags(html))) {
      return 'accepted:page-opened';
    }
    return 'failed:unconfirmed-page';
  }

  // 목적마다 폼이 따로 있는 페이지는 모든 폼을 제출해야
  // 모든 목적이 꺼집니다. 하나라도 실패하면 실패로 기록합니다.
  if (candidates.length > 10) return 'failed:too-many-forms';
  for (let i = 0; i < candidates.length; i++) {
    const result = submitUnsubscribeForm(candidates[i]);
    if (result.indexOf('accepted') !== 0) return result;
  }
  return 'accepted:form-all';
}

// ------------------------------------------------------------
// mailto 수신거부는 토큰 주소로 메일을 한 통 보냅니다.
// 제목이 링크에 적혀 있으면 그 제목을 그대로 씁니다.
// ------------------------------------------------------------
function executeUnsubscribeMailto(mailto) {
  const match = String(mailto).match(/^mailto:([^?]+)(?:\?(.*))?$/i);
  if (!match) return 'failed:bad-mailto';
  const address = decodeURIComponent(match[1]);
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(address)) return 'failed:bad-mailto';

  let subject = 'unsubscribe';
  (match[2] || '').split('&').forEach(function (pair) {
    const eq = pair.indexOf('=');
    if (eq > 0 && pair.slice(0, eq).toLowerCase() === 'subject') {
      subject = decodeURIComponent(pair.slice(eq + 1).replace(/\+/g, ' '));
    }
  });

  GmailApp.sendEmail(address, subject, 'unsubscribe');
  return 'accepted:mailto';
}

function isUnsubscribeDoneText(html) {
  const text = stripTags(html);
  // "아직 수신거부되지 않았습니다", "not unsubscribed yet" 같은
  // 부정형·실패 문구가 있으면 완료로 보지 않습니다.
  if (/not\s+(yet\s+)?unsubscribed|unsubscribe.*(failed|error)|수신\s*거부.*(실패|되지\s*않|안\s*됐|오류)/i
      .test(text)) {
    return false;
  }
  return /수신\s*거부.*(완료|처리|되었습니다)|더\s*이상.*받지\s*않|unsubscribed|unsubscribe.*(successful|complete|confirmed)|successfully\s+unsubscribed|opted\s+out|already\s+unsubscribed/i
    .test(text);
}

// 로그인·결제·인증번호 입력 페이지인지 봅니다.
// 비밀번호 칸이 없는 SSO 로그인이나 인증번호 폼도 막기 위해서입니다.
function isLoginOrPaymentPage(html) {
  if (/type\s*=\s*["']password["']/i.test(html)) return true;
  const text = stripTags(html);
  return /로그인|sign\s*in|log\s*in|인증번호|verification\s*code|카드\s*번호|card\s*number|결제\s*정보|payment\s*details/i
    .test(text);
}

// ------------------------------------------------------------
// https 주소만 여는 가져오기 도우미입니다.
// 이동(redirect)은 최대 5번까지 직접 따라가며,
// http로 내려가거나 내부 주소로 가면 중단합니다.
// ------------------------------------------------------------
function fetchHttps(url, options) {
  let current = url;
  let method = (options.method || 'get').toLowerCase();
  let payload = options.payload;
  const follow = options.followRedirects !== false;

  for (let hop = 0; hop <= 5; hop++) {
    if (!isSafeHttpsUrl(current)) throw new Error('unsafe-url');

    const params = {
      method: method,
      followRedirects: false,
      muteHttpExceptions: true,
      headers: { Accept: 'text/html,application/xhtml+xml' }
    };
    if (payload !== undefined) {
      params.payload = payload;
      params.contentType = options.contentType || 'application/x-www-form-urlencoded';
    }

    const response = UrlFetchApp.fetch(current, params);
    const code = response.getResponseCode();
    const headers = {};
    const rawHeaders = response.getHeaders() || {};
    Object.keys(rawHeaders).forEach(function (name) {
      headers[name.toLowerCase()] = rawHeaders[name];
    });
    const location = headers.location
      ? resolveUrl(current, decodeHtmlEntities(headers.location))
      : '';

    if (code >= 300 && code < 400 && location) {
      if (!follow) {
        return { code: code, body: '', finalUrl: current, location: location };
      }
      current = location;
      // 307·308은 요청 방식과 본문을 그대로 유지합니다.
      // 그 밖의 이동에서 POST는 GET으로 바꿉니다.
      if (code !== 307 && code !== 308 && method !== 'get') {
        method = 'get';
        payload = undefined;
      }
      continue;
    }

    // 페이지 문자셋을 보고 본문을 읽습니다.
    // EUC-KR 페이지를 UTF-8로 읽으면 한국어 라벨이 깨집니다.
    let charset = 'UTF-8';
    const charsetMatch = String(headers['content-type'] || '')
      .match(/charset=([A-Za-z0-9._-]+)/i);
    if (charsetMatch) charset = charsetMatch[1];
    let body;
    try {
      body = response.getContentText(charset);
    } catch (e) {
      body = response.getContentText();
    }
    return { code: code, body: body, finalUrl: current, location: location };
  }
  throw new Error('too-many-redirects');
}

function isSafeHttpsUrl(url) {
  const match = String(url || '')
    .match(/^https:\/\/([^/?#@:]+)(?::(\d+))?(?:[/?#]|$)/i);
  if (!match) return false;
  const host = match[1].toLowerCase().replace(/\.$/, '');
  const port = match[2] || '';
  // 표준 https 포트만 허용합니다.
  if (port && port !== '443') return false;
  // 내부 주소로 보이는 호스트명은 열지 않습니다.
  // 공개 호스트명이 내부 주소로 해석되는 경우까지는
  // Apps Script에서 막을 수 없어 잔여 위험으로 남습니다.
  if (host === 'localhost' ||
      /\.(local|internal|intranet|lan|home|corp)$/.test(host)) {
    return false;
  }
  if (/^\d+\.\d+\.\d+\.\d+$/.test(host)) return false;
  return host.indexOf('.') > 0;
}

// 상대 주소를 기준 주소에 붙여 절대 주소로 만듭니다.
function resolveUrl(base, relative) {
  // http:나 javascript: 같은 다른 방식 주소는 그대로 돌려줍니다.
  // 여는 쪽의 isSafeHttpsUrl 검사가 https가 아니면 중단합니다.
  if (/^[A-Za-z][A-Za-z0-9+.-]*:/.test(relative)) return relative;
  const baseMatch = String(base).match(/^(https:\/\/[^/]+)(\/[^?#]*)?/i);
  if (!baseMatch) return relative;
  if (relative.indexOf('//') === 0) return 'https:' + relative;
  if (relative.indexOf('/') === 0) return baseMatch[1] + relative;
  const basePath = baseMatch[2] || '/';
  const dir = basePath.slice(0, basePath.lastIndexOf('/') + 1);
  return baseMatch[1] + dir + relative;
}

// ------------------------------------------------------------
// 페이지 HTML에서 폼들을 꺼냅니다.
// 각 입력 칸의 이름·종류·값과 주변 글자(라벨)를 함께 모읍니다.
// ------------------------------------------------------------
function parseForms(html, baseUrl) {
  const forms = [];
  const formPattern = /<form\b([^>]*)>([\s\S]*?)<\/form>/gi;
  let formMatch;

  while ((formMatch = formPattern.exec(html || '')) !== null) {
    const formAttrs = parseAttrs(formMatch[1]);
    const inner = formMatch[2];
    const form = {
      action: resolveUrl(baseUrl, decodeHtmlEntities(formAttrs.action || baseUrl)),
      method: (formAttrs.method || 'get').toLowerCase(),
      inputs: [],
      buttons: [],
      text: stripTags(inner).replace(/\s+/g, ' ').trim(),
      hasSelect: /<select\b/i.test(inner),
      hasTextarea: /<textarea\b/i.test(inner)
    };

    const inputPattern = /<input\b([^>]*)>/gi;
    let inputMatch;
    while ((inputMatch = inputPattern.exec(inner)) !== null) {
      const attrs = parseAttrs(inputMatch[1]);
      form.inputs.push({
        type: (attrs.type || 'text').toLowerCase(),
        name: attrs.name || '',
        id: attrs.id || '',
        value: attrs.value !== undefined ? decodeHtmlEntities(attrs.value) : '',
        checked: /\bchecked\b/i.test(inputMatch[1]),
        label: labelTextFor(inner, attrs.id, inputMatch.index)
      });
    }

    const buttonPattern = /<button\b([^>]*)>([\s\S]*?)<\/button>/gi;
    let buttonMatch;
    while ((buttonMatch = buttonPattern.exec(inner)) !== null) {
      const attrs = parseAttrs(buttonMatch[1]);
      form.buttons.push({
        type: (attrs.type || 'submit').toLowerCase(),
        name: attrs.name || '',
        value: attrs.value !== undefined ? decodeHtmlEntities(attrs.value) : '',
        text: stripTags(buttonMatch[2]).replace(/\s+/g, ' ').trim()
      });
    }

    forms.push(form);
  }
  return forms;
}

function parseAttrs(text) {
  const attrs = {};
  const pattern = /([A-Za-z-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/g;
  let match;
  while ((match = pattern.exec(text || '')) !== null) {
    attrs[match[1].toLowerCase()] =
      match[2] !== undefined ? match[2] :
      match[3] !== undefined ? match[3] : match[4];
  }
  return attrs;
}

// 입력 칸의 라벨 글자를 찾습니다.
// <label for="아이디">가 있으면 그 내용을, 없으면 주변 글자를 씁니다.
function labelTextFor(html, id, index) {
  if (id) {
    const escaped = id.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const labelMatch = html.match(
      new RegExp('<label\\b[^>]*for\\s*=\\s*["\']' + escaped + '["\'][^>]*>([\\s\\S]*?)</label>', 'i')
    );
    if (labelMatch) return stripTags(labelMatch[1]).replace(/\s+/g, ' ').trim();
  }
  // 입력 칸을 감싼 <label>이 있으면 그 내용만 씁니다.
  // 주변 글자를 넓게 긁으면 제출 버튼의 "수신거부" 같은 말이
  // 체크박스 뜻으로 잘못 읽힐 수 있기 때문입니다.
  const labelStart = html.lastIndexOf('<label', index);
  const labelEnd = html.indexOf('</label>', index);
  if (labelStart >= 0 && labelEnd > index &&
      html.indexOf('</label>', labelStart) === labelEnd) {
    return stripTags(html.slice(labelStart, labelEnd)).replace(/\s+/g, ' ').trim();
  }
  // 라벨이 없으면 입력 칸 바로 뒤의 글자만 씁니다.
  const after = html.slice(index, index + 300);
  const textAfter = after.slice(after.indexOf('>') + 1).split('<')[0];
  return stripTags(textAfter).replace(/\s+/g, ' ').trim();
}

// ------------------------------------------------------------
// 수신거부·수신 설정 폼으로 보이는지 판단합니다.
// 검색 폼이나 로그인 폼은 후보에서 뺍니다.
// ------------------------------------------------------------
function isUnsubscribeFormCandidate(form) {
  if (form.inputs.some(function (input) { return input.type === 'password'; })) {
    return false;
  }
  // 로그인·결제·인증번호 폼과 다시 구독시키는 폼은 후보에서 뺍니다.
  if (/로그인|sign\s*in|log\s*in|인증번호|verification\s*code|카드\s*번호|card\s*number|결제|payment/i
      .test(form.text || '')) {
    return false;
  }
  const buttonText = form.buttons.map(function (b) { return b.text; }).join(' ') +
    ' ' + form.inputs
      .filter(function (input) { return input.type === 'submit'; })
      .map(function (input) { return input.value; }).join(' ');
  if (/다시\s*구독|resubscribe|subscribe\s+again/i.test(buttonText) &&
      !/수신\s*거부|unsubscribe/i.test(buttonText)) {
    return false;
  }
  if (/수신\s*거부|unsubscribe|opt[\s-]?out/i.test(buttonText)) return true;

  const hasChoice = form.inputs.some(function (input) {
    return input.type === 'checkbox' || input.type === 'radio';
  });
  return hasChoice &&
    /모두|전체|수신|저장|확인|완료|save|confirm|submit|update/i.test(buttonText);
}

// ------------------------------------------------------------
// 목적 선택 폼을 모든 목적이 꺼진 상태로 제출합니다.
//
// 체크박스 뜻은 라벨로 구분합니다.
//   - "수신거부할 목적"을 고르는 칸이면 전부 체크합니다.
//   - "받을 목적"을 고르는 칸이면 전부 체크를 풉니다.
//   - 뜻을 알 수 없는 칸이 있으면 제출하지 않습니다.
// 라디오는 모두·전체·받지 않음 선택지를 고릅니다.
// ------------------------------------------------------------
function submitUnsubscribeForm(form) {
  if (form.hasSelect || form.hasTextarea) return 'failed:unsupported-form';
  if (!isSafeHttpsUrl(form.action)) return 'failed:unsafe-form-action';

  const fields = [];
  const radioGroups = {};

  for (let i = 0; i < form.inputs.length; i++) {
    const input = form.inputs[i];
    const meaning = (input.name + ' ' + input.id + ' ' + input.value + ' ' + input.label)
      .toLowerCase();

    if (input.type === 'hidden') {
      // 숨은 칸에 수신 동의 값이 들어 있으면 체크를 풀어도
      // 동의로 제출될 수 있으므로 중단합니다.
      if (/opt[_-]?in|subscribe|수신\s*동의|동의/.test(meaning) &&
          /^(true|1|yes|y|on)$/i.test(input.value.trim())) {
        return 'failed:hidden-opt-in';
      }
      if (input.name) fields.push([input.name, input.value]);
    } else if (input.type === 'checkbox') {
      if (!input.name) continue;
      if (/unsubscribe|opt[\s-]?out|수신\s*거부|수신\s*중단|받지\s*않/.test(meaning)) {
        fields.push([input.name, input.value || 'on']);
      } else if (/subscribe|receive|newsletter|marketing|수신|동의|알림|소식|광고/.test(meaning)) {
        // 받을 목적을 고르는 칸이므로 체크를 풀어 제출에서 뺍니다.
      } else {
        return 'failed:unknown-checkbox';
      }
    } else if (input.type === 'radio') {
      if (!input.name) continue;
      if (!radioGroups[input.name]) radioGroups[input.name] = [];
      radioGroups[input.name].push(input);
    } else if (input.type === 'submit' || input.type === 'button' ||
               input.type === 'image' || input.type === 'reset') {
      // 제출 버튼은 아래에서 하나만 골라 넣습니다.
    } else if (['text', 'email', 'tel', 'number', 'date', 'search', 'url']
        .indexOf(input.type) >= 0) {
      // 개인정보·결제 입력 칸이 있는 폼은 자동 처리하지 않습니다.
      // 이미 채워진 이메일·전화번호를 다른 주소로 보내는 것도 막습니다.
      if (input.type === 'email' || input.type === 'tel' ||
          /email|phone|tel|card|password|otp|이메일|전화|휴대폰|카드|계좌|인증/.test(meaning)) {
        return 'failed:personal-input';
      }
      if (!input.value) return 'failed:input-required';
      if (input.name) fields.push([input.name, input.value]);
    } else {
      return 'failed:unsupported-input-' + input.type;
    }
  }

  const groupNames = Object.keys(radioGroups);
  for (let g = 0; g < groupNames.length; g++) {
    const options = radioGroups[groupNames[g]];
    const chosen = options.filter(function (option) {
      const meaning = (option.value + ' ' + option.label).toLowerCase();
      // "전체 메일 받기", "All emails"처럼 받는 쪽 선택지를
      // 모두 끄는 것으로 잘못 고르면 안 됩니다.
      // 끄는 뜻이 분명한 선택지만 고릅니다.
      if (/받기|receive|all\s+emails|모두\s*수신(?!\s*거부)|전체\s*수신(?!\s*거부)/.test(meaning) &&
          !/unsubscribe|수신\s*거부/.test(meaning)) {
        return false;
      }
      return /받지\s*않|수신\s*거부|unsubscribe|opt[\s-]?out|^none$|\bnone\b|아니요/.test(meaning);
    })[0];
    if (!chosen) return 'failed:unknown-radio';
    fields.push([groupNames[g], chosen.value || 'on']);
  }

  const button = chooseSubmitButton(form);
  if (button && button.name) fields.push([button.name, button.value]);

  const encoded = fields.map(function (pair) {
    return encodeURIComponent(pair[0]) + '=' + encodeURIComponent(pair[1]);
  }).join('&');

  let res;
  if (form.method === 'post') {
    res = fetchHttps(form.action, {
      method: 'post',
      contentType: 'application/x-www-form-urlencoded',
      payload: encoded
    });
  } else {
    const separator = form.action.indexOf('?') >= 0 ? '&' : '?';
    res = fetchHttps(form.action + (encoded ? separator + encoded : ''), { method: 'get' });
  }

  if (res.code < 200 || res.code >= 400) return 'failed:form-http-' + res.code;
  const responseHtml = res.body || '';
  if (isLoginOrPaymentPage(responseHtml)) return 'failed:login-required';
  if (/captcha|로봇이 아닙니다|보안 문자/i.test(responseHtml)) {
    return 'failed:captcha';
  }
  if (isUnsubscribeDoneText(responseHtml)) return 'accepted:form';
  // 제출 뒤에도 같은 선택 폼이 그대로 보이면 접수됐다고 보지 않습니다.
  const remaining = parseForms(responseHtml, res.finalUrl)
    .filter(isUnsubscribeFormCandidate);
  if (remaining.length > 0) return 'failed:unconfirmed-form';
  if (/실패|오류|error|failed/i.test(stripTags(responseHtml))) {
    return 'failed:form-error';
  }
  return 'accepted:form';
}

// 제출 버튼 중 모두 수신거부, 그다음 수신거부, 그다음 저장·확인 순으로 고릅니다.
function chooseSubmitButton(form) {
  const buttons = form.buttons
    .filter(function (b) { return b.type === 'submit'; })
    .map(function (b) { return { name: b.name, value: b.value, text: b.text }; })
    .concat(form.inputs
      .filter(function (input) { return input.type === 'submit'; })
      .map(function (input) {
        return { name: input.name, value: input.value, text: input.value };
      }));

  const priorities = [
    /모두.*수신\s*거부|전체.*수신\s*거부|unsubscribe\s+from\s+all|unsubscribe\s+all/i,
    /수신\s*거부|unsubscribe|opt[\s-]?out/i,
    /저장|확인|완료|save|confirm|submit|update/i
  ];
  for (let p = 0; p < priorities.length; p++) {
    const found = buttons.filter(function (b) { return priorities[p].test(b.text); })[0];
    if (found) return found;
  }
  return buttons[0] || null;
}
