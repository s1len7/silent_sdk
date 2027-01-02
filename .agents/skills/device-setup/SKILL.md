---
name: device-setup
description: 장비 셋업 모듈을 새로 만들거나 고치고 새 장비를 등록할 때 쓰는 절차 묶음. 모듈 패턴·등록·검증 기준과 Windows setup-<기능>.ps1 템플릿·PowerShell 5.1 함정을 다룬다.
metadata:
  author: silent
  origin: custom
---

> 작성일: 2026-12-31 · 갱신일: 2027-01-03 · 기준 도구: Windows PowerShell 5.1(버전 미확인·환경 미설치), PSScriptAnalyzer 1.25.0 · 검증 환경: Windows 장비 셋업 스크립트 기준, 이번 갱신은 문서 검토만

# 장비 셋업 모듈

| 문서 | 쓰는 때 |
| --- | --- |
| [references/device-setup-modules.md](references/device-setup-modules.md) | 장비 셋업 모듈 추가·수정, 새 장비 등록. 기존 모듈 패턴, README 형식, 전체 셋업 등록, 텔레메트리·광고 OFF, SKIP 판정과 깨뜨려 복구 검증, 실장비 검증 |
| [references/ps-setup-module.md](references/ps-setup-module.md) | Windows setup 모듈(`devices/desktop/scripts`, `devices/generic-windows/scripts`의 `setup-<기능>.ps1`)을 새로 만들거나 고칠 때. 템플릿, Windows PowerShell 5.1 함정, 검증 절차 |

- 규칙 정본은 루트·[devices/desktop/AGENTS.md](../../../devices/desktop/AGENTS.md)·[devices/generic-windows/AGENTS.md](../../../devices/generic-windows/AGENTS.md)와 [device-and-setup.md](../../../.silent/rules/device-and-setup.md)를 따른다.
