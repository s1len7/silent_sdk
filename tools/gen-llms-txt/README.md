# gen-llms-txt

`silent_sdk`의 핵심 지침·규칙·스킬·아키텍처·가이드·도구 목차를 한 장의 `llms.txt`로 자동 생성하고, GitHub Pages 정적 페이지(`docs/index.html`·`docs/dashboard.html`)를 저장소 정본 문서에서 생성하는 도구 모음이다.

| 파일 | 역할 |
| --- | --- |
| `gen_llms_txt.py` | 루트 `llms.txt` 생성 및 최신성 검사(`--check`) |
| `gen_deps.py` | `docs/architecture/org-chart.md`를 파싱해 외부 의존성 관제판 `docs/index.html` 생성·검사(`--check`) |
| `gen_dashboard.py` | `config/*.md`, `devices/README.md`, `docs/guides/*-oss.md`, `.agents/skills/README.md`, `silent-hub` 문서·설정을 파싱해 인터랙티브 시각화 대시보드 `docs/dashboard.html` 생성·검사(`--check`) |

## 사용

```bash
python3 tools/gen-llms-txt/gen_llms_txt.py           # 루트 llms.txt 갱신
python3 tools/gen-llms-txt/gen_llms_txt.py --check   # 드리프트 검사 (불일치 시 exit 1)
python3 tools/gen-llms-txt/gen_deps.py               # docs/index.html 갱신
python3 tools/gen-llms-txt/gen_deps.py --check       # 드리프트 검사 (불일치 시 exit 1)
python3 tools/gen-llms-txt/gen_dashboard.py          # docs/dashboard.html 갱신
python3 tools/gen-llms-txt/gen_dashboard.py --check  # 드리프트 검사 (불일치 시 exit 1)
```

`.githooks/check-llms-txt.sh`가 세 생성기의 `--check`를 모두 실행하므로, 원본 문서를 고친 뒤에는 같은 변경에서 생성 결과를 다시 만들어 커밋한다.
