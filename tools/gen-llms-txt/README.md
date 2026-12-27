# gen-llms-txt

`silent_sdk`의 핵심 지침·규칙·스킬·아키텍처·가이드·도구 목차를 한 장의 `llms.txt`로 자동 생성하는 도구다.

| 파일 | 역할 |
| --- | --- |
| `gen_llms_txt.py` | 루트 `llms.txt` 생성 및 최신성 검사(`--check`) |

## 사용

```bash
python3 tools/gen-llms-txt/gen_llms_txt.py           # 루트 llms.txt 갱신
python3 tools/gen-llms-txt/gen_llms_txt.py --check   # 드리프트 검사 (불일치 시 exit 1)
```
