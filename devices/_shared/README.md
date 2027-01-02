# devices/_shared

여러 장비 공용 파일 중 의존성 분리 후 결정이 필요한 항목만 남긴 폴더다. 일반 공용 라이브러리는 [tools/shared](../../tools/shared/README.md), Claude Code 훅은 [tools/claude-hooks](../../tools/claude-hooks/README.md)로 옮겼다.

## 주요 파일

| 파일 | 역할 |
| --- | --- |
| `setup_log_shipper.sh` | 셋업 실패 로그 전송 유틸리티 (opt-in: 환경변수·`.env`에 수신 주소·토큰·공개키를 모두 지정할 때만 동작) |
| `lib-sdk-prefix.ps1` | 저장소 접두어 추출 헬퍼 (개인화 제거 전까지 유지) |
