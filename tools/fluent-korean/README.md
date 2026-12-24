# fluent-korean

모든 AI 에이전트가 조사·어미가 붙은 완전한 한국어 문장으로 답하게 하는 지침을, 에이전트별 전역 지침 파일에 마커 블록으로 넣고 빼는 도구입니다.

- 본문 원본: [fluent-korean.md](fluent-korean.md) ([snflkd/fluent-korean](https://github.com/snflkd/fluent-korean) 코딩 지침 유지판 복사본, MIT)
- 대상 에이전트: silent_sdk 에이전트 규칙 표(`lib-agent-rules.ps1` / `lib_agent_rules.sh`)의 설치된 에이전트 전부
- 셋업 모듈(`setup-fluent-korean.ps1` / `setup_fluent_korean.sh`)이 최초 실행 때 기본 켜짐을 적용하고, 이후 켜고 끄기는 토글 스크립트가 맡습니다. 셋업 재실행은 꺼둔 상태를 되돌리지 않습니다.

## 사용법

Windows (PowerShell):

```powershell
& "$HOME\silent_sdk\tools\fluent-korean\toggle-fluent-korean.ps1" status
& "$HOME\silent_sdk\tools\fluent-korean\toggle-fluent-korean.ps1" on
& "$HOME\silent_sdk\tools\fluent-korean\toggle-fluent-korean.ps1" off "Codex"
```

macOS·Linux:

```bash
~/silent_sdk/tools/fluent-korean/toggle-fluent-korean.sh status
~/silent_sdk/tools/fluent-korean/toggle-fluent-korean.sh on
~/silent_sdk/tools/fluent-korean/toggle-fluent-korean.sh off "Codex"
```

- `on`은 블록을 삽입하거나 최신 본문으로 교체합니다. 에이전트 이름을 생략하면 설치된 전 에이전트에 적용합니다.
- `off`는 블록만 제거하고 파일의 나머지 내용은 보존합니다.
- `status`는 실제 파일을 읽어 ON, STALE(본문이 원본과 다름), OFF, NOT INSTALLED로 표시합니다.
- 본문([fluent-korean.md](fluent-korean.md))을 고친 뒤에는 `on`을 다시 실행해 전 에이전트에 동기화합니다.
- 변경은 새 에이전트 세션부터 적용됩니다.
