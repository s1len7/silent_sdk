# migrate-tools-layout

기존 `tools/<tool>/` 아래 흩어진 런타임 산출물(`logs/`, `state/`, `output/`, `*.log`, `*.jsonl`)을 표준 **`.runtime/` 단일 격리 구조**(`docs/agent/rules/coding-and-logging.md` §7)로 옮기는 **일회용 이전 도구**입니다.

- 기본값은 `dry-run`이며, `--apply`를 줄 때만 실제로 이동하고 해당 도구의 `.gitignore`에 `.runtime/`를 추가합니다.
- 대상 파일이 이미 존재하면 덮어쓰지 않고 건너뜁니다.
- 사람용 원샷 실행: Windows `run.bat` / Linux·macOS `run.sh`

```bash
python3 migrate.py                 # 전체 dry-run
python3 migrate.py --apply         # 전체 이전
python3 migrate.py --tool <name> --apply
```
