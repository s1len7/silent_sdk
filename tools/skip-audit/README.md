# skip-audit

셋업 모듈의 SKIP 판정 근거를 표로 뽑는 점검 도구입니다.

```powershell
py -3 tools/skip-audit/audit.py
```

실행 파일 존재, 레지스트리, 예약 작업, 서비스, 버전 비교 중 어느 신호도
없이 SKIP만 세우는 모듈을 "점검 필요"로 표시합니다.
