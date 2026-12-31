---
name: nas-ops
description: Synology NAS(ds218plus, DSM 7.4) 일상 조작·진단·보안 점검과 NAS docker 서비스 신설·이전 배포 절차 묶음. DSM이 관리하는 상태는 synowebapi 공식 API로만 바꾸고, compose 정본 작성부터 DSM API 배포, 역프록시·인증서, Homepage 등록, 백업 확인까지 다룬다.
metadata:
  author: silent
  origin: adapted
  source: https://github.com/akari-sora/synology-nas-cli
---

# NAS 운영

| 문서 | 쓰는 때 |
| --- | --- |
| [references/synology-ops.md](references/synology-ops.md) | Synology DSM 일상 조작·진단·보안 점검 (`synowebapi` 우선, SSH는 통로) |
| [references/nas-service-deploy.md](references/nas-service-deploy.md) | NAS에 docker 프로젝트 신설·이전 배포. compose 정본, DSM API 배포, `.env`·데이터 백업, 역방향 프록시·인증서, Homepage 등록, 외부 확인 |

- 운영 규칙 정본은 [devices/ds218plus/AGENTS.md](../../../devices/ds218plus/AGENTS.md)다. 프로젝트 신설·이전은 [nas-service-deploy](references/nas-service-deploy.md), DSM 조작·진단은 [synology-ops](references/synology-ops.md)를 따른다.
