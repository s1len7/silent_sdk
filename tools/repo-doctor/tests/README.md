# repo-doctor tests

`tools/repo-doctor/`의 `--env` 사전점검과 `--check-env-example` 대조 검사 단위 테스트다. 외부 네트워크와 실제 서비스를 쓰지 않는다.

```bash
python3 -m unittest discover -s tools/repo-doctor/tests
```

- `test_env_preflight.py`: env 키 `SET`/`MISSING` 마스킹(값 비출력), `core.hooksPath` 검사, `SILENT_SDK_DIR` 재정의·기본 경로, `config/ports.md` 포트 겹침(문서화=WARN, 미문서화=ERROR), `.env.example` 누락 키 대조, `doctor.py` 플래그 위임과 기존 기본 모드 유지
