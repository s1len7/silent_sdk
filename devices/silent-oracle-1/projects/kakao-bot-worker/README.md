# kakao-bot-worker

카카오 단톡봇 워커. Supabase `bot_events` 큐를 폴링해 명령을 처리하고 콜백 답장을 보낸다.

## 명령

- `도움말`: 명령 목록. 빈 호출도 도움말로 본다.
- `에코 <문장>`: 문장을 그대로 돌려준다.
- `저장 <링크 또는 메모>`: 방별 지식베이스에 저장한다. 링크면 제목과 본문 앞부분을
  추출해 추출식 요약과 출처를 함께 저장한다.
- `찾기 <검색어>`: 같은 방 지식베이스에서 상위 3건을 번호·제목·요약·출처로 답한다.
- `삭제 <번호 또는 검색어>`: 같은 방 지식베이스 항목을 지운다. 검색어가 여러 건 걸리면 지우지 않고 번호로 고르게 한다.
- `질문 <질문>`: 같은 방 지식베이스 검색 결과를 근거로 답하고 출처를 붙인다.
  무료 LLM 연동 전까지는 검색 근거 답장이다.
- `번역 <문장>`: Azure Translator로 한↔베 자동 판별 번역한다.
- 그 외: 알 수 없는 명령 안내와 도움말 유도.

지식베이스는 워커 로컬 SQLite 파일(`KNOWLEDGE_DB`, 기본 `knowledge.db`)에
`botGroupKey`로 방을 구분해 저장한다.

## 권한과 호출 제한

- 조회 명령(`도움말`, `에코`, `저장`, `찾기`, `삭제`, `질문`, `번역`)은 누구나 쓸 수 있다.
- 실행·승인 계열은 소유자만 쓸 수 있는 틀만 있고 아직 명령은 없다.
  소유자는 환경변수 `OWNER_BOT_USER_KEY`로 지정하며, 비어 있으면 실행 계열을 전부 거부한다.
- 사용자별 분당 호출 제한 기본 10회(`RATE_LIMIT_PER_MINUTE`로 조정).
  초과하면 안내 답장을 보낸다.
- 감사 로그는 명령, botUserKey·botGroupKey 해시 앞부분, 결과, 소요 시간을 logfmt로 남긴다.
  콜백 토큰과 원문 전체는 남기지 않는다.

## 구성

- `worker.py`: Python 표준 라이브러리만 사용. 2초 간격 폴링
- `test_worker.py`: 단위 테스트 (`python3 test_worker.py`)
- `kakao-bot-worker.service`: systemd 사용자 서비스

## 동작

1. `bot_events`에서 `status=pending` 행을 오래된 순으로 읽는다.
2. `MESSAGE_CREATE`면 `content`를 명령으로 해석해 simpleText로 콜백 답장한다.
   - `POST https://kapi.kakao.com/v1/bot/callback`
   - 헤더 `Authorization: KakaoAK <봇 토큰>`, `X-Bot-Callback-Token: <d.callbackToken>`
   - 콜백 토큰은 받은 지 5분이 지나면 만료라, 오래된 행은 답장 없이 `failed`로 표시한다.
3. 성공하면 `status=done`, 실패하면 `status=failed`와 `attempts` 증가, `last_error` 기록.
4. 로그는 logfmt로 `worker.log`에 남긴다. 콜백 토큰과 비밀값은 남기지 않는다.
5. 시작할 때와 이후 1시간마다(`CLEANUP_INTERVAL_SECONDS`) 보관 기간이 지난
   `bot_events` 행(기본 30일)과 로그 줄(기본 90일)을 자동 삭제한다.
   저장 지식은 삭제 명령으로 지울 때까지 남는다.

## 환경 파일

VM `~/kakao-bot-worker/.env` (권한 600)에만 둔다(비밀값 취급 기준: [SECURITY.md](../../../../SECURITY.md)).

- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`: Vaultwarden `SUPABASE_SERVICE_ROLE_KEY`
- `KAKAO_BOT_TOKEN`: Vaultwarden `KAKAO_BOT_TOKEN`
- `POLL_SECONDS`: 선택, 기본 2
- `OWNER_BOT_USER_KEY`: 선택, 소유자 botUserKey. 비면 실행 계열 전부 거부
- `RATE_LIMIT_PER_MINUTE`: 선택, 기본 10
- `KNOWLEDGE_DB`: 선택, 지식베이스 SQLite 경로. 기본 `knowledge.db`
- `AZURE_TRANSLATOR_API_KEY`: Vaultwarden `AZURE_TRANSLATOR_API_KEY`
- `AZURE_TRANSLATOR_REGION`: 선택, 기본 `koreacentral`
- `EVENT_RETENTION_DAYS`: 선택, 큐 이벤트 보관 일수. 기본 30
- `LOG_RETENTION_DAYS`: 선택, 워커·감사 로그 보관 일수. 기본 90
- `CLEANUP_INTERVAL_SECONDS`: 선택, 자동 삭제 주기 초. 기본 3600

## 배포와 운영

```bash
mkdir -p ~/kakao-bot-worker ~/.config/systemd/user
cp worker.py ~/kakao-bot-worker/
cp kakao-bot-worker.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now kakao-bot-worker
systemctl --user status kakao-bot-worker
tail -f ~/kakao-bot-worker/worker.log
```

- 호출 허용 IP: 카카오 문서는 봇 API 호출 IP 등록을 필수로 안내한다.
  콘솔에서 제한 없음 상태면 답장이 될 수 있으나, 보안상 이 VM 공인 IP만
  허용하는 쪽이 맞다. 공인 IP는 Ephemeral이라 재시작 시 바뀔 수 있다.

## 카드·버튼

공식 문서 기준 단체방(일반·오픈·팀채팅) 지원 범위 안에서만 쓴다.
퀵리플라이와 캐러셀은 채널채팅 전용이라 쓰지 않는다.

- `도움말`: 텍스트 카드 + 메시지 버튼(저장·찾기·번역 예시).
  버튼을 누르면 `messageText`가 사용자 발화로 자동 전송되고 라우터가 처리한다.
  발화에 `@silent` 멘션이 붙어 와도 떼고 처리한다.
- `저장` 완료: 텍스트 카드. 링크면 출처 웹링크 버튼이 붙는다.
- `찾기`·`질문` 결과: 리스트 카드. 출처가 링크면 항목 링크와 출처 버튼이 붙는다.
