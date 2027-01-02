# 테스트

`tests/`의 단위 테스트다. 외부 네트워크와 실제 서비스를 쓰지 않는다.

| 파일 | 대상 |
| --- | --- |
| `test_channel_ops.py` | `tools/channel-ops/channel_ops.py`의 백업·회전·마스킹 동작 |
| `test_stale_paths.py` | `tools/` 기본 경로 회귀 검사 |
| `test_setup_log_shipper_calls.py` | 셋업 로그 전송(`setup-log-shipper.ps1`) 호출부가 선언된 매개변수만 쓰는지, 데스크톱 Claude 설정 백업이 로컬에만 남는지, `setup_log_shipper.sh` 플래그 일치 회귀 검사 |
| `test_http_timeouts.py` | `tools/`·`devices/`의 Python·셸·PowerShell HTTP 호출 타임아웃 누락 회귀 검사 |
| `test_ps_python_resolver.py` | `*.ps1`·`*.psm1`의 검증 없는 bare `python`/`python3` 호출(WindowsApps 스텁) 회귀 검사와 공용 `tools/shared/lib-python.ps1` 사용 강제 |
| `test_resilience_caps.py` | `tools/`·`devices/`의 재시작 상한(RestartCount 3)·systemd/launchd 백오프·무한 루프·무한 로그 리다이렉트 회귀 검사 |
| `test_exception_handling.py` | 비-`silent-hub` 도구의 무음 실패 회귀 검사: `channel_ops` 429 파싱 폴백 디버그 로그, `silent-inbox` 세션 파일 로드 경고, `auto-update` 상태·헬스체크 실패 경고 |
| `test_message_format.py` | `tools/message-format/message_format.py`의 `[Pickle] ` 접두사·메시지 분할·절단·오류/오프라인 포맷 동작 |
| `test_message_format_hook.py` | `tools/message-format/check_outbound_format.py`와 `.githooks/check-message-format.sh`의 외부 발신 양식 검사: 접두사 누락·금지 태그·잘못된 접두사 리터럴·allowlist 경계 |
| `test_list_skills.py` | `tools/list-skills/list_skills.py`의 출처별 그룹·필터·README 최신성 |
| `test_check_silent_log_hook.py` | `.githooks/check-silent-log.sh`의 무음 예외(`except`·`catch {}`)·콘솔 출력 우회 검사 |
| `test_docs_layout.py` | `.agents/`(스킬만)·`docs/`(에이전트+사람 문서) 배치 회귀 검사: `llms.txt` 색인 범위, `.agents/`에 표준 항목만 존재, 이관한 옛 `.agents/` 경로 잔여 참조 0건 |
| `test_private_files_guard.py` | `.githooks/check-private-files.sh` 회귀 검사: 루트 공개 `USER.md` 허용, 하위 폴더 `USER.md`·`MEMORY.md` 차단 |
| `test_tools_readme.py` | `tools/README.md` 최신성 회귀 검사: 모든 도구·`silent-hub` 모듈 폴더 링크, 명명 규칙 표·예약 접두사·동결 예외 목록이 실제 도구 폴더와 일치 |
| `test_bat_log.py` | `tools/silent-log/bat-log.bat` 공통 진행 로그 헬퍼와 `tools/**/*.bat` 25개의 헬퍼 경로·로그 지점·인코딩·줄바꿈·괄호·레이블 정적 검사 |
| `test_commit_msg_hook.py` | `.githooks/commit-msg`의 영문 전용 커밋 메시지 검사: 영문·이모지·`#` 주석·GitHub `Merge`/`Revert` 제목 줄 통과, 한글·자모·CJK 제목·본문 차단과 수정 안내 |
| `test_hardcoded_paths.py` | 저장소 코드·스크립트(`.ps1`·`.psm1`·`.bat`·`.cmd`·`.sh`·`.py`·`.mjs`·`.js`·`.ts`)의 하드코딩된 `Program Files`·사용자 홈 경로 회귀 검사(허용 예외는 사유 명시) |
| `test_gitignore_rotated_logs.py` | 회전된 실행 로그(`*.log.1`~`.log.3` 등 `*.log.[0-9]*`)가 루트·`tools/silent-hub/.gitignore`에서 무시되는지 `git check-ignore`로 검증 |
| `test_gitignore_silent_memory.py` | `.silent/memory/`의 누적 로컬 기록(일지·캐시·원시 로그·초안)이 `.gitignore`로 무시되고 정제 공용 파일만 추적되는지 `git check-ignore`·`git ls-files`로 검증 |
| `test_prune_tmp.py` | `tools/repo-doctor/doctor.py --prune-tmp`의 기본 드라이런(삭제 없음)·`--apply` 7일 초과만 삭제·`tmp/reports`/`tmp/logs`/숨김 보호·심볼릭 링크 탈출 방어 |
| `test_workflow_scripts.py` | `.github/workflows/*.yml`의 `actions/github-script` `script:` 블록 JS 구문 회귀 검사: YAML `#` 주석 오삽입(템플릿 리터럴·문자열·블록 주석·`#privateField` 오탐 제외)과 `node --check`(설치 시) 구문 검증 |
| `test_silent_inbox_log_rotation.py` | `devices/ds218plus/projects/silent-inbox/server.py`의 `messages.jsonl`·`logs/arrivals.jsonl` JSONL 회전(1 MB × 3개 보관) 동작 |

## 실행

```bash
python3 -m unittest discover -s tests -v
```

- 실패 시 종료 코드가 0이 아니므로 CI·로컬 확인에 그대로 쓸 수 있다.
- 테스트 결과는 표준 오류에 로그가 섞여 나올 수 있다(라이브러리 콘솔 출력). 요약은 `OK`/`FAILED` 줄이다.

## 덮는 범위

- 마스킹: Discord 토큰·Bearer·AWS·GitHub·Slack·개인키·URL 쿼리·대입문, JSON과 MD 양쪽.
- 백업: 파일명(`YYYY-MM-DD-<채널명>`), JSON 스키마, 메시지 순서(오래된 순), 기준 시각 이전 제외.
- 페이지네이션: `before` 커서, 최대 페이지 초과 시 `truncated`.
- 회전 경계: 200/201건, 7일 미만/이상, 드라이런은 쓰기 요청 없음.
- apply: 새 채널 생성 → 이름 변경 → 공지 게시 → 고정 순서, 카테고리·권한 덮어쓰기 복사, 삭제 요청 없음.
- 멱등·충돌: 새 채널이 이미 있으면 재사용, 아카이브 이름 충돌이면 실패(exit 1).
- 클라이언트: 429 재시도(대기값 확인)와 한도 초과, 401/403 보고와 상세 마스킹, 삭제 메서드 부재.
- 로그: 공용 `tools/silent-log/silent_log.py`를 import하는지, 출력 줄이 원본과 같은지 확인하는 테스트.
- 엔드투엔드: 로컬 `http.server` 목 서버로 실제 `urllib` 경로(백업·회전·429 재시도)를 확인.